# -*- coding: utf-8 -*-
"""
希沃白板5 EasiNote5 5.2.4.11451 · 形状识别笔「直线标准化」补丁生成器

与轻白板版本的区别：
  - 目标 DLL 为白板5原版备份 EasiNote5-Cvte.Paint.Shell.dll.before-en5-*
  - Drawing(0) 分支增加 WinRT pointList.Count 阈值检查，避免大曲率曲线被误判为直线
  - 创建直线时使用用户原始笔迹点，包围矩形沿用 WinRT 识别结果（保持原形）

等长 IL 代码区替换（IL_01F4 ~ IL_024D，共 0x5A 字节）：

    if (kind == Drawing) {
        raw = this.<原始笔迹点>;
        if (raw.Count >= 2 && pointList.Count <= 6) {
            pointList = raw;
            CreateShapeElement(ShapeType.Line);
        }
        goto LOOP_NEXT;
    }
    goto 原 switch（三角形/矩形/圆形等分支完全保持原样）

保底：
  - 原版 DLL SHA256 + 代码区特征字节校验
  - 只替换等长代码区，不改 PE 结构、不改方法体长度
  - 生成/部署脚本可用 `python -S` 零第三方依赖运行
"""
import hashlib
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")

# 自动选取最新的白板5原版备份
_candidates = [os.path.join(BACKUP, f) for f in os.listdir(BACKUP)
               if f.startswith("EasiNote5-Cvte.Paint.Shell.dll.before-en5-")]
ORIG = max(_candidates, key=os.path.getmtime) if _candidates else None
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.patched")

METHOD_OFF = 0x3ADC8
EXPECTED_SHA = "b3acb028320abc22"  # 仅前缀校验在下方完成
EXPECTED_SHA_FULL = None  # 由备份文件自身哈希决定

REGION_IL = 0x1F4
REGION_LEN = 0x5A
REGION_OFF = METHOD_OFF + REGION_IL
NEXT_IL = 0x24E
LOOP_NEXT_IL = 0x314

PRESERVE = [
    (0x3B01D, struct.pack("<i", 129), "case0(Drawing) 原 leave 目标"),
    (0x3B067, b"\x19", "三角形点数检查 ldc.i4.3"),
    (0x3B06D, b"\x0c", "三角形 ShapeType.Triangle(12)"),
]

# IL token
TOK_CS = 0x040006C6
TOK_THIS = 0x040006C2
TOK_RAW = 0x040006B3
TOK_PL = 0x040006C4
TOK_GETCOUNT = 0x0A0000A5
TOK_CREATE = 0x0600112A

# 直线判定阈值：WinRT Drawing 输出点数上限
LINE_POINT_LIMIT = 6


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
    """生成 0x5A 字节 IL。布局见模块文档。"""
    b = bytearray()

    # kind 检查：kind != 0 -> 原 switch
    b += _ldloc(0x0A)
    brtrue_rel = NEXT_IL - (REGION_IL + 4)
    b += bytes((0x2D, brtrue_rel))

    # raw = closure.CS.<4__this>.rawPoints
    b += _ldloc(8)
    b += _ldfld(TOK_CS)
    b += _ldfld(TOK_THIS)
    b += _ldfld(TOK_RAW)
    b += bytes((0x13, 7))            # stloc.s 7

    # raw.Count >= 2
    b += _ldloc(7)
    b += _callvirt(TOK_GETCOUNT)
    b += b"\x18"                     # ldc.i4.2
    pos_blt = len(b)
    b += bytes((0x32, 0))            # blt.s NEXT (patched later)

    # WinRT pointList.Count <= LINE_POINT_LIMIT，否则视为曲线
    b += _ldloc(8)
    b += _ldfld(TOK_PL)
    b += _callvirt(TOK_GETCOUNT)
    b += bytes((0x1F, LINE_POINT_LIMIT))  # ldc.i4.s N
    pos_bgt = len(b)
    b += bytes((0x35, 0))            # bgt.un.s NEXT (patched later)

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
    b += b"\x38" + struct.pack("<i", 0)  # br (patched later)

    # 回填短分支
    b[pos_blt + 1] = (NEXT_IL - (REGION_IL + pos_blt + 2)) & 0xFF
    b[pos_bgt + 1] = (NEXT_IL - (REGION_IL + pos_bgt + 2)) & 0xFF
    rel = LOOP_NEXT_IL - (REGION_IL + pos_br + 5)
    b[pos_br + 1:pos_br + 5] = struct.pack("<i", rel)

    # NOP 填充到等长
    if len(b) > REGION_LEN:
        raise RuntimeError("IL 长度超限: %d > %d" % (len(b), REGION_LEN))
    b += b"\x00" * (REGION_LEN - len(b))

    print("  IL 实际指令 %d 字节，NOP 填充 %d 字节" % (pos_br + 5, REGION_LEN - pos_br - 5))
    return bytes(b)


REGION_NEW = build_region()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(data, patched):
    ok = True
    actual = bytes(data[REGION_OFF:REGION_OFF + REGION_LEN])
    if patched:
        flag = "OK" if actual == REGION_NEW else "MISMATCH"
        if actual != REGION_NEW:
            ok = False
        print(f"  [{flag}] 0x{REGION_OFF:X} 直线代码区 ({REGION_LEN} 字节)")
    for off, expect_bytes, desc in PRESERVE:
        actual_bytes = bytes(data[off:off + len(expect_bytes)])
        flag = "OK" if actual_bytes == expect_bytes else "MISMATCH"
        if actual_bytes != expect_bytes:
            ok = False
        print(f"  [{flag}] 0x{off:X}: {actual_bytes.hex()} (期望 {expect_bytes.hex()}) - {desc}")
    return ok


def verify_original_region(data):
    head = bytes(data[REGION_OFF:REGION_OFF + 8])
    expect = bytes.fromhex("1B19730800000A13")
    if head != expect:
        print("ERROR: 原版代码区特征不符:", head.hex(), "期望:", expect.hex())
        return False
    return True


def build():
    if not ORIG or not os.path.isfile(ORIG):
        print("ERROR: 缺少白板5原版备份")
        return 1
    digest = sha256(ORIG)
    if not digest.startswith(EXPECTED_SHA):
        print("ERROR: 白板5原版哈希前缀不符:", digest[:16], "期望:", EXPECTED_SHA)
        return 1
    shutil.copyfile(ORIG, OUT)
    with open(OUT, "r+b") as f:
        data = bytearray(f.read())
        print("校验原版:", ORIG)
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
    return 0


def main():
    if "--verify" in sys.argv:
        path = OUT if os.path.isfile(OUT) else (ORIG or "")
        print("校验:", path)
        data = open(path, "rb").read()
        return 0 if verify(data, patched=(path == OUT)) else 1
    return build()


if __name__ == "__main__":
    sys.exit(main())
