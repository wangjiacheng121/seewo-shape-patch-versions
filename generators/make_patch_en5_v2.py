# -*- coding: utf-8 -*-
"""
希沃白板5 5.2.4.11451 直线识别补丁 v2：基于原始笔迹的几何曲率判定。

原理：
  Drawing(0) 分支只做一次 call 到扩建的 SetStateMachine 方法体（helper）。
  helper 用原始笔迹点计算：
    v1 = raw[1] - raw[0]
    v2 = raw[last] - raw[0]
    area = |CrossProduct(v1, v2)|
    len2 = v2.LengthSquared
    若 area*10 <= len2（中点偏离弦长 <= 10%），视为直线；否则保持曲线。
  直线用原始笔迹点作为形状点，保证方向/长度/位置跟随用户绘制。
  三角形等原版 switch 分支字节不动。

为容纳 helper，扩展 .text 节并把 .rsrc/.reloc 向后平移 0x400 字节。
"""
import hashlib
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")
ORIG = os.path.join(BACKUP, "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v2.patched")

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

# tokens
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
    b += b"\x02"                    # ldarg.0
    b += ldfld(T_CS_SM)
    b += stloc(8)
    # closure 为 null 时直接返回（async builder 可能提前调用）
    b += ldloc(8)
    pos_null_closure = len(b)
    b += b"\x2C" + b"\x00"          # brfalse.s SKIP
    # raw = closure.CS.<>4__this.rawPoints
    b += ldloc(8) + ldfld(T_CS) + ldfld(T_THIS) + ldfld(T_RAW)
    b += stloc(7)
    # pointList null 保护（async builder 可能调用 SetStateMachine）
    b += ldloc(8) + ldfld(T_PL)
    pos_null = len(b)
    b += b"\x2C" + b"\x00"          # brfalse.s SKIP
    # v2 = raw[last] - raw[0] -> local4 (Vector)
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
    # area = |CrossProduct(v1, v2)|
    b += ldloc(4) + call(T_CROSS) + call(T_ABS)
    # area*10
    b += b"\x1F\x0A" + b"\x6C" + b"\x5A"
    # 栈: [len2, area*10]；若 len2 < area*10（曲线）-> SKIP
    pos_gt = len(b)
    b += b"\x37" + b"\x00"          # blt.un.s SKIP
    # pointList = raw
    b += ldloc(8) + ldloc(7) + stfld(T_PL)
    # CreateShapeElement(ShapeType.Line)
    b += ldloc(8) + b"\x17" + callvirt(T_CREATE)
    # SKIP:
    skip = len(b)
    b += b"\x2A"                    # ret
    b[pos_null_closure + 1] = (skip - (pos_null_closure + 2)) & 0xFF
    b[pos_null + 1] = (skip - (pos_null + 2)) & 0xFF
    b[pos_gt + 1] = (skip - (pos_gt + 2)) & 0xFF
    return bytes(b)


def build_region():
    b = bytearray()
    b += ldloc(0x0A)
    b += bytes((0x2D, NEXT_IL - (REGION_IL + 4)))
    b += b"\x02"                    # ldarg.0 (this state machine)
    b += b"\x02"                    # ldarg.0 (IAsyncStateMachine arg)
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

    # ---- PE header ----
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

    for name, off, vsize, vaddr, rawsize, rawptr in secs:
        print("section", name, "vsize", hex(vsize), "vaddr", hex(vaddr), "raw", hex(rawptr), hex(rawsize))

    # move .rsrc/.reloc back by SHIFT
    for name, off, vsize, vaddr, rawsize, rawptr in secs:
        if name in (".rsrc", ".reloc"):
            chunk = bytes(data[rawptr:rawptr + rawsize])
            data[rawptr + SHIFT:rawptr + SHIFT + rawsize] = chunk
            data[rawptr:rawptr + SHIFT] = b"\x00" * SHIFT
            struct.pack_into("<I", data, off + 20, rawptr + SHIFT)
            print("moved", name, "to", hex(rawptr + SHIFT))

    # extend .text
    text = secs[0]
    tname, toff, tvsize, tvaddr, trawsize, trawptr = text
    helper_file = trawptr + trawsize
    helper_rva = tvaddr + (helper_file - trawptr)
    struct.pack_into("<I", data, toff + 8, tvsize + SHIFT)
    struct.pack_into("<I", data, toff + 16, trawsize + SHIFT)
    print("helper file", hex(helper_file), "rva", hex(helper_rva))

    # ---- helper method body ----
    code = build_helper_code()
    header = struct.pack("<HHII", 0x3013, 8, len(code), HELPER_LOCAL_SIG)
    helper = header + code
    data[helper_file:helper_file + len(helper)] = helper
    print("helper code size", len(code), "total", len(helper))

    # ---- update MethodDef 4401 RVA ----
    md_offset = 2820150            # MethodDef table file offset
    row_off = md_offset + (HELPER_RID - 1) * 18
    old_rva = struct.unpack_from("<I", data, row_off)[0]
    struct.pack_into("<I", data, row_off, helper_rva)
    print("SetStateMachine RVA", hex(old_rva), "->", hex(helper_rva))

    # ---- patch MoveNext region ----
    region = build_region()
    data[REGION_OFF:REGION_OFF + REGION_LEN] = region
    print("MoveNext region patched, len", len(region))

    # verify preserve bytes
    for off, exp, desc in [
        (0x3B01D, b"\x81\x00\x00\x00", "case0 leave"),
        (0x3B067, b"\x19", "triangle count"),
        (0x3B06D, b"\x0C", "triangle ShapeType"),
    ]:
        act = bytes(data[off:off + len(exp)])
        print(("OK" if act == exp else "MISMATCH"), hex(off), desc)

    open(OUT, "wb").write(data)
    print("written", OUT, "sha256", sha256(data))


if __name__ == "__main__":
    main()
