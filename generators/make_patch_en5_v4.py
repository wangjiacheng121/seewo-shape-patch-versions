# -*- coding: utf-8 -*-
"""
希沃白板5 EasiNote5 5.2.4.11451 · 直线识别补丁 v4（组合判定安全版）

背景：
  v1 用 WinRT pointList.Count<=6 判定直线，大曲率曲线停留久时 WinRT
  输出点数被简化到<=6，导致曲线被误判为直线。
  v2/v3 尝试几何曲率判定 + 扩建 SetStateMachine helper + 平移 PE 节：
    - v2 因节的移动顺序错误导致 BadImageFormatException 闪退
    - v3 修复了 PE 移动，但劫持 SetStateMachine 被 async builder 误调用，
      且漏设 boundingRect，导致识别后轨迹消失
  v4 回到 v1 的等长 IL 替换路线：不改 PE、不劫持任何方法，仅在原
  0x5A 字节日志区内改写 Drawing(0) 分支的判定条件。

判定（双重条件，都满足才标准化为直线）：
  1) 原始笔迹点数 <= RAW_POINT_LIMIT（默认 8）
  2) WinRT pointList.Count <= 6（v1 原条件）
  且 raw.Count >= 2

原理：
  原始笔迹由 OnDeviceMove 按位移阈值采样（去抖），直线通常只有几个点，
  曲线点明显更多；且 Recognize 传入的是排除停顿点后的轨迹，
  因此原始点数不受"停留时间长"影响，能可靠区分曲线与直线。

文件名/产物：Cvte.Paint.Shell.dll.en5.v4.patched
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")

ORIG = os.path.join(BACKUP, "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146")
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v4.patched")

METHOD_OFF = 0x3ADC8
REGION_IL = 0x1F4
REGION_LEN = 0x5A
REGION_OFF = METHOD_OFF + REGION_IL
NEXT_IL = 0x24E
LOOP_NEXT_IL = 0x314

RAW_POINT_LIMIT = 8

# IL token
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

    # kind != 0 -> 原 switch
    b += _ldloc(0x0A)
    brtrue_rel = NEXT_IL - (REGION_IL + 4)
    b += bytes((0x2D, brtrue_rel))

    # raw = closure.CS.<>4__this.rawPoints
    b += _ldloc(8)
    b += _ldfld(TOK_CS)
    b += _ldfld(TOK_THIS)
    b += _ldfld(TOK_RAW)
    b += bytes((0x13, 7))  # stloc.s 7

    # 判定1：raw.Count <= RAW_POINT_LIMIT，否则曲线 -> NEXT
    b += _ldloc(7)
    b += _callvirt(TOK_GETCOUNT)
    b += bytes((0x1F, RAW_POINT_LIMIT))  # ldc.i4.s LIMIT
    pos_bgt_raw = len(b)
    b += bytes((0x35, 0))  # bgt.un.s NEXT

    # 判定2：WinRT pointList.Count <= 6，否则曲线 -> NEXT
    b += _ldloc(8)
    b += _ldfld(TOK_PL)
    b += _callvirt(TOK_GETCOUNT)
    b += bytes((0x1F, 6))  # ldc.i4.s 6
    pos_bgt_pl = len(b)
    b += bytes((0x35, 0))  # bgt.un.s NEXT

    # 判定3：raw.Count >= 2，否则 -> NEXT
    b += _ldloc(7)
    b += _callvirt(TOK_GETCOUNT)
    b += b"\x18"  # ldc.i4.2
    pos_blt = len(b)
    b += bytes((0x32, 0))  # blt.s NEXT

    # pointList = raw
    b += _ldloc(8)
    b += _ldloc(7)
    b += _stfld(TOK_PL)

    # CreateShapeElement(ShapeType.Line = 1)
    b += _ldloc(8)
    b += b"\x17"
    b += _callvirt(TOK_CREATE)

    # goto LOOP_NEXT
    pos_br = len(b)
    b += b"\x38" + struct.pack("<i", 0)

    # 回填短分支
    for p in (pos_bgt_raw, pos_bgt_pl, pos_blt):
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
    actual = bytes(data[REGION_OFF:REGION_OFF + REGION_LEN])
    if patched:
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
    shutil_copy(ORIG, OUT)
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


def shutil_copy(src, dst):
    import shutil
    shutil.copyfile(src, dst)


if __name__ == "__main__":
    print("IL 使用字节:", USED, "/", REGION_LEN, "剩余:", REGION_LEN - USED)
    sys.exit(build())
