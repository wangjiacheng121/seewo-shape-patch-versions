# -*- coding: utf-8 -*-
"""
希沃白板5 5.2.4.11451 直线识别补丁 v3：原始笔迹几何曲率判定（PE 安全版）

v2 崩溃根因：移动 .rsrc/.reloc 节时从前向后移动，.rsrc 新位置覆盖了
.reloc 原数据，导致 BadImageFormatException。v3 从后向前移动，并追加
文件长度、完整校验。

算法：
  Drawing(0) 分支调用 helper（复用 SetStateMachine 方法体 RVA）：
    v1 = raw[1] - raw[0]
    v2 = raw[last] - raw[0]
    area = |CrossProduct(v1, v2)|
    len2 = v2.LengthSquared
    若 len2 >= area*10（第 2 点偏离首尾弦 <= 10%），设置
    pointList = raw 并创建 ShapeType.Line；否则保持原笔迹。

三角形/矩形/圆形等 switch 分支字节完全不动。
"""
import hashlib
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")
ORIG = os.path.join(BACKUP, "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v3.patched")

METHOD_OFF = 0x3ADC8
REGION_IL = 0x1F4
REGION_LEN = 0x5A
REGION_OFF = METHOD_OFF + REGION_IL
NEXT_IL = 0x24E
LOOP_NEXT_IL = 0x314

SHIFT = 0x400
HELPER_RID = 4401
HELPER_TOKEN = 0x06000000 | HELPER_RID
HELPER_LOCAL_SIG = 0x11000294

T_CS_SM = 0x040006D0
T_CS = 0x040006C6
T_THIS = 0x040006C2
T_RAW = 0x040006B3
T_PL = 0x040006C4
T_GETCOUNT = 0x0A0000A5
T_GETITEM = 0x0A0000A6
T_PTSUB = 0x0A00007B
T_CROSS = 0x0A000B7C
T_ABS = 0x0A000081
T_LEN2 = 0x0A00008D
T_CREATE = 0x0600112A

METHODDEF_OFF = 0x2B0836
METHODDEF_ROW = 18


def tok(t):
    return struct.pack("<I", t)


def ldloc(i):
    return bytes((0x11, i))


def ldloca(i):
    return bytes((0x12, i))


def stloc(i):
    return bytes((0x13, i))


def ldfld(t):
    return b"\x7B" + tok(t)


def stfld(t):
    return b"\x7D" + tok(t)


def callvirt(t):
    return b"\x6F" + tok(t)


def call(t):
    return b"\x28" + tok(t)


def build_helper_code():
    b = bytearray()

    # closure = this.CS
    b += b"\x02"
    b += ldfld(T_CS_SM)
    b += b"\x25"                    # dup
    pos_null = len(b)
    b += b"\x2C" + b"\x00"          # brfalse.s SKIP
    b += stloc(8)

    # raw = closure.CS.<>4__this.rawPoints
    b += ldloc(8) + ldfld(T_CS) + ldfld(T_THIS) + ldfld(T_RAW)
    b += stloc(7)

    # v2 = raw[last] - raw[0] -> local4
    b += ldloc(7)
    b += ldloc(7) + callvirt(T_GETCOUNT) + b"\x17" + b"\x59" + callvirt(T_GETITEM)
    b += ldloc(7) + b"\x16" + callvirt(T_GETITEM)
    b += call(T_PTSUB) + stloc(4)

    # len2 = v2.LengthSquared -> stack
    b += ldloca(4) + call(T_LEN2)

    # v1 = raw[1] - raw[0] -> stack
    b += ldloc(7) + b"\x17" + callvirt(T_GETITEM)
    b += ldloc(7) + b"\x16" + callvirt(T_GETITEM)
    b += call(T_PTSUB)

    # area*10 = |cross(v1,v2)| * 10
    b += ldloc(4) + call(T_CROSS) + call(T_ABS)
    b += b"\x1F\x0A" + b"\x6C" + b"\x5A"

    # stack: [len2, area*10]; if len2 < area*10 -> curve -> SKIP
    pos_lt = len(b)
    b += b"\x37" + b"\x00"          # blt.un.s SKIP

    # pointList = raw
    b += ldloc(8) + ldloc(7) + stfld(T_PL)
    # CreateShapeElement(ShapeType.Line)
    b += ldloc(8) + b"\x17" + callvirt(T_CREATE)

    skip = len(b)
    b += b"\x2A"                    # ret
    b[pos_null + 1] = (skip - (pos_null + 2)) & 0xFF
    b[pos_lt + 1] = (skip - (pos_lt + 2)) & 0xFF
    return bytes(b)


def build_region():
    b = bytearray()
    b += ldloc(0x0A)
    b += bytes((0x2D, NEXT_IL - (REGION_IL + 4)))
    b += b"\x02"                    # this
    b += b"\x02"                    # stateMachine
    b += call(HELPER_TOKEN)
    b += b"\x38" + struct.pack("<i", LOOP_NEXT_IL - (REGION_IL + len(b) + 5))
    if len(b) > REGION_LEN:
        raise RuntimeError("region too long %d" % len(b))
    b += b"\x00" * (REGION_LEN - len(b))
    return bytes(b)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    data = bytearray(open(ORIG, "rb").read())
    print("orig sha256:", sha256(data))
    print("orig size:", len(data))

    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    sec_tab = pe_off + 24 + opt_size
    secs = []
    for i in range(num_sec):
        off = sec_tab + i * 40
        name = bytes(data[off:off + 8]).rstrip(b"\x00").decode("ascii", "replace")
        vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, off + 8)
        secs.append((name, off, vsize, vaddr, rawsize, rawptr))
        print("section", name, "vsize", hex(vsize), "vaddr", hex(vaddr),
              "raw", hex(rawptr), hex(rawsize))

    # 文件末尾追加 SHIFT 字节，供节数据后移
    data.extend(b"\x00" * SHIFT)

    # 从后向前移动节，避免覆盖（v2 的致命 bug）
    moved = sorted([s for s in secs if s[0] in (".rsrc", ".reloc")],
                   key=lambda x: x[5], reverse=True)
    for name, off, vsize, vaddr, rawsize, rawptr in moved:
        chunk = bytes(data[rawptr:rawptr + rawsize])
        new_raw = rawptr + SHIFT
        data[new_raw:new_raw + rawsize] = chunk
        data[rawptr:new_raw] = b"\x00" * SHIFT
        struct.pack_into("<I", data, off + 20, new_raw)
        print("moved", name, hex(rawptr), "->", hex(new_raw))

    # 扩展 .text（虚拟大小与原始大小）
    tname, toff, tvsize, tvaddr, trawsize, trawptr = secs[0]
    helper_file = trawptr + trawsize
    helper_rva = tvaddr + (helper_file - trawptr)
    struct.pack_into("<I", data, toff + 8, tvsize + SHIFT)
    struct.pack_into("<I", data, toff + 16, trawsize + SHIFT)
    print("helper file", hex(helper_file), "rva", hex(helper_rva))

    # 写入 helper 方法体
    code = build_helper_code()
    header = struct.pack("<HHII", 0x3013, 8, len(code), HELPER_LOCAL_SIG)
    helper = header + code
    data[helper_file:helper_file + len(helper)] = helper
    print("helper code size", len(code), "total", len(helper))

    # 更新 MethodDef 4401 的 RVA
    row_off = METHODDEF_OFF + (HELPER_RID - 1) * METHODDEF_ROW
    old_rva = struct.unpack_from("<I", data, row_off)[0]
    struct.pack_into("<I", data, row_off, helper_rva)
    print("SetStateMachine RVA", hex(old_rva), "->", hex(helper_rva))

    # 替换 Drawing 分支代码区
    region = build_region()
    data[REGION_OFF:REGION_OFF + REGION_LEN] = region

    # 校验保留字节
    for off, exp, desc in [
        (0x3B01D, b"\x81\x00\x00\x00", "case0 leave"),
        (0x3B067, b"\x19", "triangle count"),
        (0x3B06D, b"\x0C", "triangle ShapeType"),
    ]:
        act = bytes(data[off:off + len(exp)])
        print(("OK" if act == exp else "MISMATCH"), hex(off), desc)

    open(OUT, "wb").write(data)
    print("written", OUT, "sha256", sha256(data), "size", len(data))


if __name__ == "__main__":
    main()
