# -*- coding: utf-8 -*-
"""规划 v7：把几何共线判定内联进 90 字节等长区，计算所需字节数。

判定算法（用 raw 原始笔迹点，不受停顿点影响的首尾弦判定）：
  p0 = raw[0]
  p1 = raw[1]
  pl = raw[last]
  v1 = p1 - p0          # 首段向量
  v2 = pl - p0          # 首尾弦向量
  len2 = v2.LengthSquared
  cross = |CrossProduct(v1, v2)|
  if len2 >= cross * K: 直线（偏离弦 <= 1/K）-> 标准化
  else: 曲线 -> 走回原分支保留手绘

注意：raw 含停顿点，但首尾弦判定只看首段与首尾弦的夹角，停顿点
聚集在末端不影响 v1/v2 的方向关系，能可靠区分直线与曲线。
"""
import struct

REGION_IL = 0x1F4
REGION_LEN = 0x5A
NEXT_IL = 0x24E
LOOP_NEXT_IL = 0x314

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

K = 10  # len2 >= cross*10 视为直线（首段偏离首尾弦 < 10%）


def tok(t):
    return struct.pack("<I", t)


def ldloc(i):
    return bytes((0x11, i)) if i < 4 else bytes((0x11, 0xFE)) + struct.pack("<H", i)


def stloc(i):
    return bytes((0x10, i)) if i < 4 else bytes((0x10, 0xFE)) + struct.pack("<H", i)


def ldloca(i):
    return bytes((0x12, i)) if i < 4 else bytes((0x12, 0xFE)) + struct.pack("<H", i)


def ldfld(t):
    return b"\x7B" + tok(t)


def stfld(t):
    return b"\x7D" + tok(t)


def callvirt(t):
    return b"\x6F" + tok(t)


def call(t):
    return b"\x28" + tok(t)


segs = []
b = bytearray()

def emit(name, data):
    segs.append((name, len(data)))
    b.extend(data)

# kind != 0 -> 原 switch
emit("ldloc.kind+brtrue", ldloc(0x0A) + bytes((0x2D, 0)))

# raw = closure.CS.<>4__this.rawPoints  -> local7
emit("raw->loc7", ldloc(8) + ldfld(TOK_CS) + ldfld(TOK_THIS) + ldfld(TOK_RAW) + stloc(7))

# raw.Count >= 2 保护
emit("raw.Count>=2", ldloc(7) + callvirt(TOK_GETCOUNT) + b"\x18" + bytes((0x32, 0)))

# raw.Count >= 3 保护（几何判定需要 raw[1] 和 raw[last]）
emit("raw.Count>=3", ldloc(7) + callvirt(TOK_GETCOUNT) + b"\x19" + bytes((0x32, 0)))

# v2 = raw[last] - raw[0] -> local4
emit("v2=raw[last]-raw[0]", ldloc(7) + ldloc(7) + callvirt(TOK_GETCOUNT) + b"\x17" + b"\x59" + callvirt(TOK_GETITEM)
     + ldloc(7) + b"\x16" + callvirt(TOK_GETITEM) + call(TOK_PTSUB) + stloc(4))

# len2 = v2.LengthSquared (栈)
emit("len2", ldloca(4) + call(TOK_LEN2))

# v1 = raw[1] - raw[0] (栈)
# 注意：raw[1] 用 index 1 (ldc.i4.1 = 0x17), raw[0] 用 index 0 (ldc.i4.0 = 0x16)
emit("v1=raw[1]-raw[0]", ldloc(7) + b"\x17" + callvirt(TOK_GETITEM)
     + ldloc(7) + b"\x16" + callvirt(TOK_GETITEM) + call(TOK_PTSUB))

# cross = |CrossProduct(v1, v2)| * K   (栈: v1, 然后 ldloc4=v2)
emit("cross*K", ldloc(4) + call(TOK_CROSS) + call(TOK_ABS) + bytes((0x1F, K)) + b"\x6C" + b"\x5A")

# stack: [len2, cross*K]; if len2 < cross*K -> curve -> NEXT
emit("blt.curve", bytes((0x37, 0)))

# pointList = raw
emit("pointList=raw", ldloc(8) + ldloc(7) + stfld(TOK_PL))

# CreateShapeElement(ShapeType.Line = 1)
emit("create", ldloc(8) + b"\x17" + callvirt(TOK_CREATE))

# goto LOOP_NEXT
emit("br.loop", b"\x38" + struct.pack("<i", 0))

total = len(b)
print("总字节数:", total, "/", REGION_LEN, "剩余:", REGION_LEN - total)
for name, sz in segs:
    print(f"  {sz:3d}  {name}")
if total > REGION_LEN:
    print("超限", total - REGION_LEN, "字节")
