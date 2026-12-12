# -*- coding: utf-8 -*-
"""规划：用 WinRT pointList 的点做共线判定，计算 IL 字节数。

pointList 是 List<Point>，是 WinRT 识别结果。
- 直线：2~3 个点，共线
- 曲线：3+ 个点，不共线（有转折）

判定：
  if pointList.Count < 2 -> NEXT
  if pointList.Count > 3 -> NEXT (多点，必是曲线)
  p0 = pointList[0], p1 = pointList[1], pl = pointList[Count-1]
  v1 = p1 - p0, v2 = pl - p0
  len2 = v2.LengthSquared
  cross = |CrossProduct(v1, v2)|
  if len2 >= cross*K -> 直线 -> 标准化
  else -> NEXT (保留手绘)

注意：pointList 点数已经过 WinRT 简化，若曲线被简化为 3 点，
这 3 点通常不共线（保留转折），故可区分。
"""
import struct

REGION_LEN = 0x5A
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


segs = []
b = bytearray()


def emit(name, data):
    segs.append((name, len(data)))
    b.extend(data)


# kind != 0 -> 原 switch
emit("ldloc.kind + brtrue", b"\x11\x0A" + b"\x2D\x00")

# pl = closure.pointList -> local6 (直接用 field)
emit("pl->loc6", b"\x11\x08" + b"\x7B" + tok(TOK_PL) + b"\x13\x06")

# pl.Count >= 2
emit("pl.Count>=2", b"\x11\x06" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x18" + b"\x32\x00")

# pl.Count <= 3
emit("pl.Count<=3", b"\x11\x06" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x19" + b"\x35\x00")

# v2 = pl[last] - pl[0] -> local4
emit("v2", b"\x11\x06" + b"\x11\x06" + b"\x6F" + tok(TOK_GETCOUNT) + b"\x17\x59" + b"\x6F" + tok(TOK_GETITEM)
     + b"\x11\x06" + b"\x16" + b"\x6F" + tok(TOK_GETITEM) + b"\x28" + tok(TOK_PTSUB) + b"\x13\x04")

# len2 = v2.LengthSquared (栈)
emit("len2", b"\x12\x04" + b"\x28" + tok(TOK_LEN2))

# v1 = pl[1] - pl[0] (栈)
emit("v1", b"\x11\x06" + b"\x17" + b"\x6F" + tok(TOK_GETITEM)
     + b"\x11\x06" + b"\x16" + b"\x6F" + tok(TOK_GETITEM) + b"\x28" + tok(TOK_PTSUB))

# cross*K
emit("cross*K", b"\x11\x04" + b"\x28" + tok(TOK_CROSS) + b"\x28" + tok(TOK_ABS) + bytes((0x1F, K)) + b"\x6C" + b"\x5A")

# if len2 < cross*K -> curve -> NEXT
emit("blt.curve", b"\x37\x00")

# raw = closure.CS.<>4__this.rawPoints -> local7
emit("raw->loc7", b"\x11\x08" + b"\x7B" + tok(TOK_CS) + b"\x7B" + tok(TOK_THIS) + b"\x7B" + tok(TOK_RAW) + b"\x13\x07")

# pointList = raw
emit("pl=raw", b"\x11\x08" + b"\x11\x07" + b"\x7D" + tok(TOK_PL))

# CreateShapeElement(ShapeType.Line=1)
emit("create", b"\x11\x08" + b"\x17" + b"\x6F" + tok(TOK_CREATE))

# br LOOP
emit("br.loop", b"\x38" + struct.pack("<i", 0))

total = len(b)
print("总字节数:", total, "/", REGION_LEN, "剩余:", REGION_LEN - total)
for name, sz in segs:
    print(f"  {sz:3d}  {name}")
if total > REGION_LEN:
    print("超限", total - REGION_LEN)
