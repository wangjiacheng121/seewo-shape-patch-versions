# -*- coding: utf-8 -*-
"""
希沃白板5 EasiNote5 5.2.4.11451 · 直线补丁 v7（几何共线判定，保留大曲率手绘）

背景：
  v5  pointList<=3  -> 直线可用，但大曲率曲线(3点)被误判为直线
  v6  pointList==2  -> 曲线对了，但直线(WinRT 输出 3 点)无法标准化
  结论：pointList 点数无法区分直线与简化曲线，必须做几何共线判定。

v7 方案（避开 v3 致命缺陷）：
  v3 劫持 SetStateMachine 放几何 helper，被 async builder 误调用、漏设
  boundingRect，导致识别后轨迹消失。
  v7 改为：把 CreateShapeElement(rid=4394) 方法体搬到 PE 扩展区，在入口
  加曲率判定；仅 shapeType==Line(1) 时判定，曲率大直接 ret（不创建形状，
  原始手绘由 AsInk 保留）。三角形/矩形/圆因 shapeType!=1 跳过判定，完全
  不受影响。CreateShapeElement 不被 async builder 调用，无 v3 副作用。

几何判据（用 WinRT pointList 的 3 点共线性）：
  pl=closure.pointList; if Count<2 or Count>3 -> ret(保留手绘)
  v1=pl[1]-pl[0], v2=pl[last]-pl[0]
  len2=v2.LengthSquared; cross=|CrossProduct(v1,v2)|
  if len2 >= cross*K -> 共线(直线) -> pointList=raw -> 原创建逻辑
  else -> ret(不创建，保留手绘)

MoveNext 等长区恢复 v5 逻辑（pointList<=3 -> CreateShapeElement），
最终曲率判定在 CreateShapeElement 内部。

PE 扩展复用 v3 已验证做法：从后向前移动 .rsrc/.reloc，避免覆盖。
"""
import hashlib
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")
ORIG = os.path.join(BACKUP, "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v7.patched")

METHOD_OFF = 0x3ADC8
REGION_IL = 0x1F4
REGION_LEN = 0x5A
REGION_OFF = METHOD_OFF + REGION_IL
NEXT_IL = 0x24E
LOOP_NEXT_IL = 0x314

SHIFT = 0x400  # 必须以 v3 验证过的值为准：0x1000 会使 .text 虚拟区与 .rsrc 重叠 -> BadImageFormatException
CREATE_RID = 4394
CREATE_OFF = 0x3AA08
METHODDEF_OFF = 0x2B0836
METHODDEF_ROW = 18
# 使用 MoveNext 的 localsig（已验证含足够 local: 0..10）
CREATE_LOCAL_SIG = 0x11000294

K = 10

TOK_CS = 0x040006C6
TOK_THIS = 0x040006C2
TOK_RAW = 0x040006B3
TOK_PL = 0x040006C4
TOK_GETCOUNT = 0x0A0000A5
TOK_GETITEM = 0x0A0000A6
TOK_PTSUB = 0x0A00007B
TOK_CROSS = 0x0A000B7C
TOK_ABS = 0x0A000081
TOK_LEN2 = 0x0A00008D
TOK_CREATE = 0x0600112A


def tok(t):
    return struct.pack("<I", t)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def build_move_region():
    """MoveNext 等长区：v5 逻辑，pointList<=3 -> CreateShapeElement。"""
    b = bytearray()
    b += b"\x11\x0A"                                              # ldloc.s kind(local10)
    b += bytes((0x2D, NEXT_IL - (REGION_IL + 4)))                # brtrue.s NEXT
    b += b"\x11\x08" + b"\x7B" + tok(TOK_CS) + b"\x7B" + tok(TOK_THIS) + b"\x7B" + tok(TOK_RAW) + b"\x13\x07"  # raw->loc7
    b += b"\x11\x08" + b"\x7B" + tok(TOK_PL) + b"\x6F" + tok(TOK_GETCOUNT) + bytes((0x1F, 3))  # pl.Count<=3
    p1 = len(b)
    b += b"\x35\x00"                                              # bgt.un.s NEXT
    b += b"\x11\x07" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x18"      # raw.Count>=2
    p2 = len(b)
    b += b"\x32\x00"                                              # blt.s NEXT
    b += b"\x11\x08" + b"\x11\x07" + b"\x7D" + tok(TOK_PL)        # closure.pointList = raw
    b += b"\x11\x08" + b"\x17" + b"\x6F" + tok(TOK_CREATE)        # CreateShapeElement(1)
    pb = len(b)
    b += b"\x38" + struct.pack("<i", 0)                           # br LOOP
    for p in (p1, p2):
        b[p + 1] = (NEXT_IL - (REGION_IL + p + 2)) & 0xFF
    b[pb + 1:pb + 5] = struct.pack("<i", LOOP_NEXT_IL - (REGION_IL + pb + 5))
    assert len(b) <= REGION_LEN
    b += b"\x00" * (REGION_LEN - len(b))
    return bytes(b), pb + 5


def build_create_code(orig_code):
    """扩展区 CreateShapeElement：入口曲率判定 + 原逻辑字节。

    localsig=CREATE_LOCAL_SIG: local0=shapeElement(原用), local1=pl, local4=v2, local7=raw
    ldarg.0=closure, ldarg.1=shapeType
    """
    b = bytearray()

    # 注意：入口到原逻辑/ret 的距离超过 short 分支 ±127，全部用长分支(5字节)
    # if (shapeType != Line) -> ORIGINAL
    b += b"\x03" + b"\x17"                # ldarg.1, ldc.i4.1
    pbne = len(b)
    b += b"\x40" + struct.pack("<i", 0)   # bne.un ORIGINAL (patch, 5 bytes)

    # pl = closure.pointList -> local1
    b += b"\x02" + b"\x7B" + tok(TOK_PL) + b"\x13\x01"

    # if pl.Count < 2 -> CURVE
    b += b"\x11\x01" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x18"
    pblt2 = len(b)
    b += b"\x3F" + struct.pack("<i", 0)   # blt CURVE (patch)

    # if pl.Count > 3 -> CURVE
    b += b"\x11\x01" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x19"
    pbgt3 = len(b)
    b += b"\x42" + struct.pack("<i", 0)   # bgt.un CURVE (patch)

    # v2 = pl[last] - pl[0] -> local4
    b += b"\x11\x01" + b"\x11\x01" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x17\x59" + b"\x6F" + tok(TOK_GETITEM)
    b += b"\x11\x01" + b"\x16" + b"\x6F" + tok(TOK_GETITEM)
    b += b"\x28" + tok(TOK_PTSUB) + b"\x13\x04"

    # len2 = v2.LengthSquared (栈)
    b += b"\x12\x04" + b"\x28" + tok(TOK_LEN2)

    # v1 = pl[1] - pl[0] (栈)
    b += b"\x11\x01" + b"\x17" + b"\x6F" + tok(TOK_GETITEM)
    b += b"\x11\x01" + b"\x16" + b"\x6F" + tok(TOK_GETITEM)
    b += b"\x28" + tok(TOK_PTSUB)

    # cross*K
    b += b"\x11\x04" + b"\x28" + tok(TOK_CROSS) + b"\x28" + tok(TOK_ABS)
    b += bytes((0x1F, K)) + b"\x6C" + b"\x5A"

    # if len2 < cross*K -> CURVE
    pcurve = len(b)
    b += b"\x44" + struct.pack("<i", 0)   # blt.un CURVE (patch)

    # 共线(直线)：pointList = raw，然后走原创建逻辑
    b += b"\x02" + b"\x7B" + tok(TOK_CS) + b"\x7B" + tok(TOK_THIS) + b"\x7B" + tok(TOK_RAW) + b"\x13\x07"
    b += b"\x02" + b"\x11\x07" + b"\x7D" + tok(TOK_PL)

    p_original = len(b)
    # 原方法体（纯顺序，无相对分支，整体复制安全）
    b += orig_code

    p_curve = len(b)
    b += b"\x2A"                          # ret (曲线：不创建)

    # 回填长分支（opcode 1 字节 + operand 4 字节，目标 = 下一条指令 + rel）
    struct.pack_into("<i", b, pbne + 1, p_original - (pbne + 5))
    for p in (pblt2, pbgt3, pcurve):
        struct.pack_into("<i", b, p + 1, p_curve - (p + 5))
    return bytes(b), p_original, p_curve


def main():
    data = bytearray(open(ORIG, "rb").read())
    orig_sha = sha256(data)
    print("orig sha256:", orig_sha, "size:", hex(len(data)))

    orig_hdr = bytes(data[CREATE_OFF:CREATE_OFF + 12])
    orig_cs = int.from_bytes(orig_hdr[4:8], "little")
    orig_code = bytes(data[CREATE_OFF + 12:CREATE_OFF + 12 + orig_cs])
    assert orig_hdr.hex() == "133005007000000092020011", orig_hdr.hex()

    move_region, move_used = build_move_region()
    print("MoveNext region used:", move_used, "/", REGION_LEN)
    create_code, p_orig, p_curve = build_create_code(orig_code)
    print("CreateShapeElement new codesize: 0x%X (orig 0x%X)" % (len(create_code), orig_cs))

    # --- PE 扩展 ---
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    num_sec = struct.unpack_from("<H", data, pe_off + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe_off + 20)[0]
    sec_tab = pe_off + 24 + opt_size
    secs = []
    for i in range(num_sec):
        o = sec_tab + i * 40
        name = bytes(data[o:o + 8]).rstrip(b"\x00").decode("ascii", "replace")
        vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", data, o + 8)
        secs.append((name, o, vsize, vaddr, rawsize, rawptr))
        print("  section %-8s vsize=0x%X vaddr=0x%X raw=0x%X+0x%X" % (name, vsize, vaddr, rawptr, rawsize))

    data.extend(b"\x00" * SHIFT)
    moved = sorted([s for s in secs if s[0] in (".rsrc", ".reloc")], key=lambda x: x[5], reverse=True)
    for name, o, vsize, vaddr, rawsize, rawptr in moved:
        chunk = bytes(data[rawptr:rawptr + rawsize])
        new_raw = rawptr + SHIFT
        data[new_raw:new_raw + rawsize] = chunk
        data[rawptr:new_raw] = b"\x00" * SHIFT
        struct.pack_into("<I", data, o + 20, new_raw)
        print("  moved %s 0x%X -> 0x%X" % (name, rawptr, new_raw))

    # .text 扩展区起点 = 原 .text raw 末尾
    tname, toff, tvsize, tvaddr, trawsize, trawptr = secs[0]
    ext_file = trawptr + trawsize
    ext_rva = tvaddr + (ext_file - trawptr)
    struct.pack_into("<I", data, toff + 8, tvsize + SHIFT)
    struct.pack_into("<I", data, toff + 16, trawsize + SHIFT)
    print("  ext_file=0x%X ext_rva=0x%X" % (ext_file, ext_rva))

    # 写扩展的 CreateShapeElement 方法体：fat header(12) + code
    maxstack = 8
    new_hdr = struct.pack("<HHII", 0x3013, maxstack, len(create_code), CREATE_LOCAL_SIG)
    new_body = new_hdr + create_code
    assert len(new_body) <= SHIFT, ("ext too small", len(new_body))
    data[ext_file:ext_file + len(new_body)] = new_body

    # 更新 MethodDef 4394 的 RVA
    row_off = METHODDEF_OFF + (CREATE_RID - 1) * METHODDEF_ROW
    old_rva = struct.unpack_from("<I", data, row_off)[0]
    struct.pack_into("<I", data, row_off, ext_rva)
    print("  CreateShapeElement RVA 0x%X -> 0x%X" % (old_rva, ext_rva))

    # 替换 MoveNext 等长区
    data[REGION_OFF:REGION_OFF + REGION_LEN] = move_region

    # 校验保留字节
    checks = [
        (0x3B01D, b"\x81\x00\x00\x00", "case0 leave"),
        (0x3B067, b"\x19", "triangle count"),
        (0x3B06D, b"\x0C", "triangle ShapeType"),
    ]
    ok = True
    for off, exp, desc in checks:
        act = bytes(data[off:off + len(exp)])
        good = act == exp
        ok &= good
        print("  [%s] 0x%X %s" % ("OK" if good else "MISMATCH", off, desc))

    open(OUT, "wb").write(data)
    print("\nwritten:", OUT)
    print("sha256:", sha256(data), "size:", hex(len(data)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
