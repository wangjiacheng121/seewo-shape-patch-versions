# -*- coding: utf-8 -*-
"""
希沃白板5 EasiNote5 5.2.4.11451 · 直线识别补丁 v6（大曲率轨迹保留手绘）

背景 / v5 的缺陷：
  v5 用 kind==Drawing 且 pointList.Count<=3 判定直线。3 点的情况包含了
  「带弯折的轨迹」（WinRT 对轻度弯曲笔画也常输出 3 点），这些大曲率轨迹
  被标准化为直线，CreateShapeElement 成功后 AsInk 返回 null 把原始笔迹
  舍去 —— 用户要求：这类轨迹应保留原样，不标准化、不舍去。

v6 修复：
  直线判定收紧为 pointList.Count == 2（LINE_POINT_LIMIT=2）。
    - 直线：WinRT 输出恰好 2 个端点 -> 标准化，pointList 用 raw 还原真实轨迹
    - 任意曲率轨迹（>=3 点）：不进入直线分支，走回原 switch 的 case Drawing
      return，不创建形状 -> AsInk 返回原始 ink -> 手绘轨迹完整保留
  保留 raw.Count>=2 空轨迹保护。

为什么不用几何曲率判据：
  v3 曾劫持 SetStateMachine 作 helper 做共线判定，但被 async builder 误调用、
  漏设 boundingRect，导致识别后轨迹消失。等长 IL 区 (0x5A) 也放不下完整
  几何运算。点数 ==2 是最稳、副作用最小的判据。

等长 IL 替换区：IL_01F4 ~ IL_024D（0x5A 字节），不改 PE、不改方法体长度，
三角形/矩形/圆/多边形分支字节完全不动。

产物：Cvte.Paint.Shell.dll.en5.v6.patched
"""
import hashlib
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")

ORIG = os.path.join(BACKUP, "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v6.patched")

METHOD_OFF = 0x3ADC8
REGION_IL = 0x1F4
REGION_LEN = 0x5A
REGION_OFF = METHOD_OFF + REGION_IL
NEXT_IL = 0x24E
LOOP_NEXT_IL = 0x314

# WinRT 对直线恰好输出 2 个端点；>=3 点一律视为曲线保留手绘
LINE_POINT_LIMIT = 2

TOK_CS = 0x040006C6
TOK_THIS = 0x040006C2
TOK_RAW = 0x040006B3
TOK_PL = 0x040006C4
TOK_GETCOUNT = 0x0A0000A5
TOK_CREATE = 0x0600112A

PRESERVE = [
    (0x3B01D, b"\x81\x00\x00\x00", "case0(Drawing) 原 leave 目标"),
    (0x3B067, b"\x19", "三角形点数检查 ldc.i4.3"),
    (0x3B06D, b"\x0C", "三角形 ShapeType.Triangle(12)"),
]


def _tok(t):
    return struct.pack("<I", t)


def _ldloc(i):
    return bytes((0x11, i))


def _ldfld(t):
    return b"\x7B" + _tok(t)


def _stfld(t):
    return b"\x7D" + _tok(t)


def _callvirt(t):
    return b"\x6F" + _tok(t)


def build_region():
    b = bytearray()

    # kind != 0 -> 原 switch（三角形/矩形/圆等全部保持原样）
    b += _ldloc(0x0A)
    b += bytes((0x2D, NEXT_IL - (REGION_IL + 4)))  # brtrue.s NEXT

    # raw = closure.CS.<>4__this.<原始笔迹点>
    b += _ldloc(8)
    b += _ldfld(TOK_CS)
    b += _ldfld(TOK_THIS)
    b += _ldfld(TOK_RAW)
    b += bytes((0x13, 7))  # stloc.s 7

    # 判定：pointList.Count <= LINE_POINT_LIMIT(=2)，否则曲线 -> NEXT(保留手绘)
    b += _ldloc(8)
    b += _ldfld(TOK_PL)
    b += _callvirt(TOK_GETCOUNT)
    b += bytes((0x1F, LINE_POINT_LIMIT))  # ldc.i4.s N
    pos_bgt_pl = len(b)
    b += bytes((0x35, 0))  # bgt.un.s NEXT

    # 保护：raw.Count >= 2
    b += _ldloc(7)
    b += _callvirt(TOK_GETCOUNT)
    b += b"\x18"  # ldc.i4.2
    pos_blt = len(b)
    b += bytes((0x32, 0))  # blt.s NEXT

    # 保底：pointList.Count >= 2（==2 才标准化，避免空/单点）
    b += _ldloc(8)
    b += _ldfld(TOK_PL)
    b += _callvirt(TOK_GETCOUNT)
    b += b"\x18"  # ldc.i4.2
    pos_blt2 = len(b)
    b += bytes((0x32, 0))  # blt.s NEXT

    # pointList = raw
    b += _ldloc(8)
    b += _ldloc(7)
    b += _stfld(TOK_PL)

    # CreateShapeElement(ShapeType.Line = 1)
    b += _ldloc(8)
    b += b"\x17"  # ldc.i4.1
    b += _callvirt(TOK_CREATE)

    # goto LOOP_NEXT
    pos_br = len(b)
    b += b"\x38" + struct.pack("<i", 0)  # br

    # 回填短分支
    for p in (pos_bgt_pl, pos_blt, pos_blt2):
        b[p + 1] = (NEXT_IL - (REGION_IL + p + 2)) & 0xFF
    rel = LOOP_NEXT_IL - (REGION_IL + pos_br + 5)
    b[pos_br + 1:pos_br + 5] = struct.pack("<i", rel)

    if len(b) > REGION_LEN:
        raise RuntimeError("IL 长度超限: %d > %d" % (len(b), REGION_LEN))
    b += b"\x00" * (REGION_LEN - len(b))
    return bytes(b), pos_br + 5


REGION_NEW, USED = build_region()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def verify(data, patched):
    ok = True
    if patched:
        actual = bytes(data[REGION_OFF:REGION_OFF + REGION_LEN])
        flag = "OK" if actual == REGION_NEW else "MISMATCH"
        if actual != REGION_NEW:
            ok = False
        print(f"  [{flag}] 0x{REGION_OFF:X} 直线代码区 ({REGION_LEN} 字节)")
    for off, exp, desc in PRESERVE:
        act = bytes(data[off:off + len(exp)])
        flag = "OK" if act == exp else "MISMATCH"
        if act != exp:
            ok = False
        print(f"  [{flag}] 0x{off:X}: {act.hex()} (期望 {exp.hex()}) - {desc}")
    return ok


def verify_original_region(data):
    head = bytes(data[REGION_OFF:REGION_OFF + 8])
    expect = bytes.fromhex("1B19730800000A13")
    if head != expect:
        print("ERROR: 原版代码区特征不符:", head.hex(), "期望:", expect.hex())
        return False
    return True


def build():
    if not os.path.isfile(ORIG):
        print("ERROR: 缺少白板5原版备份:", ORIG)
        return 1
    print("校验原版:", ORIG, sha256(ORIG))
    shutil.copyfile(ORIG, OUT)
    with open(OUT, "r+b") as f:
        data = bytearray(f.read())
        if not verify(data, patched=False) or not verify_original_region(data):
            print("ERROR: 原版校验失败")
            return 1
        data[REGION_OFF:REGION_OFF + REGION_LEN] = REGION_NEW
        print("\n校验补丁:")
        if not verify(data, patched=True):
            print("ERROR: 补丁校验失败")
            return 1
        f.seek(0)
        f.write(data)
        f.truncate()
    print("\n补丁生成成功:", OUT)
    print("SHA256:", sha256(OUT))
    print("region 使用字节:", USED, "/", REGION_LEN)
    return 0


if __name__ == "__main__":
    print("IL 使用字节:", USED, "/", REGION_LEN, "剩余:", REGION_LEN - USED)
    sys.exit(build())
