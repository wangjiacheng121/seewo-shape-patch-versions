# -*- coding: utf-8 -*-
"""
希沃轻白板 EasiNote5C · 形状识别笔「直线标准化」补丁生成器

原理（等长 IL 代码区替换，不 methods 长度、不改 switch 表）：
  Cvte.Paint.Shell.dll 的 <Recognize>d__4.MoveNext 中，在取得
  InkAnalysisDrawingKind 之后、switch 之前，原版有一段仅用于写日志的 IL
  （IL_01F4 ~ IL_024D，共 0x5A 字节）。本补丁把这段代码替换为直线专用逻辑：

    if (kind == InkAnalysisDrawingKind.Drawing)   // 0 = 未识别成具体图形（直线）
    {
        rawPoints = this.<原始笔迹点字段>;
        if (rawPoints.Count >= 2)
        {
            closure.pointList = rawPoints;         // 创建形状时改用原始笔迹点
            // 用原始笔迹的首尾点构造包围矩形，避免 WinRT 输出的水平定长矩形
            closure.boundingRect = new Rect(rawPoints[0], rawPoints[Count - 1]);
            closure.CreateShapeElement(ShapeType.Line);
        }
        goto IL_0314;                              // 继续下一条识别结果
    }
    goto 原 switch（三角形/矩形/圆形等分支完全保持原样）

因此：
  - 直线：任意角度、长度、位置都由用户原始轨迹首尾点决定，不再水平定长。
  - 三角形：switch case 3/4/5/6 原样保留，绘制三角形功能不受影响。
  - 矩形/圆形/多边形：原样保留。
  - 默认开启形状识别笔由配置写入负责，与本 DLL 补丁无关。

保底设计：
  - 原版 DLL SHA256 校验；原版代码区字节校验；补丁后字节校验。
  - 只替换等长代码区，不改 PE 结构、不改方法体长度。
  - 运行时零第三方依赖；生成/部署脚本均可用 `python -S` 执行。

用法：
  python -S make_patch.py          # 从备份生成补丁版 DLL
  python -S make_patch.py --verify # 校验补丁版
"""
import hashlib
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.join(HERE, "backup", "Cvte.Paint.Shell.dll.orig")
OUT = os.path.join(HERE, "Cvte.Paint.Shell.dll.patched")

# 方法体定位（基于原版 SHA256 校验）
METHOD_OFF = 0x3ADC8
EXPECTED_SHA = "15d1625cd8689a499b11c51b3d13b011e07607769efbdc0291d50580a4569228"

# 被替换的代码区：IL_01F4 ~ IL_024D（不含 IL_024E 的 ldloc.s localA）
REGION_IL = 0x1F4
REGION_LEN = 0x5A
REGION_OFF = METHOD_OFF + REGION_IL          # 0x3AFBC
NEXT_IL = 0x24E                              # 原 switch 前置 ldloc.s
LOOP_NEXT_IL = 0x314                         # foreach 下一轮

# 三角形/其它形状相关字节必须保持原版值（用于确认没有复用三角形分支）
PRESERVE = [
    (0x3B01D, struct.pack("<i", 129), "case0(Drawing) 原 leave 目标"),
    (0x3B067, b"\x19", "三角形点数检查 ldc.i4.3"),
    (0x3B06D, b"\x0c", "三角形 ShapeType.Triangle(12)"),
]

# IL token（同一程序集内可跨方法引用）
TOK_CS = 0x040006C6       # <>c__DisplayClass4_1::CS$<>8__locals1 (1734)
TOK_THIS = 0x040006C2     # <>c__DisplayClass4_0::<>4__this      (1730)
TOK_RAW = 0x040006B3      # FastCreateShapeInkRecognizerMode 的原始笔迹点 List<Point>
TOK_POINTLIST = 0x040006C4   # <>c__DisplayClass4_1::pointList
TOK_BOUNDING = 0x040006C5    # <>c__DisplayClass4_1::boundingRect
TOK_GETCOUNT = 0x0A0000A5    # List<Point>::get_Count
TOK_GETITEM = 0x0A0000A6     # List<Point>::get_Item
TOK_RECT_CTOR = 0x0A0000AF   # Rect::.ctor(Point, Point)
TOK_CREATE = 0x0600112A      # <Recognize>g__CreateShapeElement|2


def _tok(t):
    return struct.pack("<I", t)


def _ldloc(i):
    return bytes((0x11, i))


def _stloc(i):
    return bytes((0x13, i))


def _ldfld(t):
    return b"\x7B" + _tok(t)


def _stfld(t):
    return b"\x7D" + _tok(t)


def _callvirt(t):
    return b"\x6F" + _tok(t)


def _newobj(t):
    return b"\x73" + _tok(t)


def build_region():
    """生成 0x5A 字节的直线专用 IL。

    指令布局（相对 REGION_IL）：
      00 ldloc.s kind; 02 brtrue.s -> NEXT_IL
      04 ldloc.s closure1 -> ldfld CS -> ldfld <>4__this -> ldfld rawPoints -> stloc.s raw
      1B ldloc.s raw; callvirt get_Count; ldc.i4.2; blt.s -> NEXT_IL
      21 ldloc.s closure1; ldloc.s raw; stfld pointList
      2A ldloc.s closure1; ldloc.s raw; ldc.i4.0; callvirt get_Item
      34 ldloc.s raw; dup; callvirt get_Count; ldc.i4.1; sub; callvirt get_Item
      43 newobj Rect::.ctor; stfld boundingRect
      4D ldloc.s closure1; ldc.i4.1; callvirt CreateShapeElement
      55 br -> LOOP_NEXT_IL
    """
    brtrue_rel = NEXT_IL - (REGION_IL + 4)
    blt_rel = NEXT_IL - (REGION_IL + 33)
    br_rel = LOOP_NEXT_IL - (REGION_IL + 90)

    b = bytearray()
    b += _ldloc(0x0A)                       # 00: kind
    b += bytes((0x2D, brtrue_rel))          # 02: brtrue.s NEXT_IL
    b += _ldloc(8)                          # 04: closure1
    b += _ldfld(TOK_CS)                     # 06
    b += _ldfld(TOK_THIS)                   # 0B
    b += _ldfld(TOK_RAW)                    # 10
    b += _stloc(7)                          # 15: rawPoints
    b += _ldloc(7) + _callvirt(TOK_GETCOUNT) + b"\x18"   # 17..1E
    b += bytes((0x32, blt_rel))             # 1F: blt.s NEXT_IL
    b += _ldloc(8) + _ldloc(7) + _stfld(TOK_POINTLIST)   # 21
    b += _ldloc(8) + _ldloc(7) + b"\x16" + _callvirt(TOK_GETITEM)  # 2A
    b += _ldloc(7) + b"\x25" + _callvirt(TOK_GETCOUNT) + b"\x17\x59" + _callvirt(TOK_GETITEM)  # 34
    b += _newobj(TOK_RECT_CTOR) + _stfld(TOK_BOUNDING)   # 43
    b += _ldloc(8) + b"\x17" + _callvirt(TOK_CREATE)     # 4D: ShapeType.Line
    b += b"\x38" + struct.pack("<i", br_rel)            # 55: br LOOP_NEXT_IL
    if len(b) != REGION_LEN:
        raise RuntimeError("IL 长度错误: %d != %d" % (len(b), REGION_LEN))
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
    expect = REGION_NEW if patched else bytes(data[REGION_OFF:REGION_OFF + REGION_LEN])
    if patched:
        flag = "OK" if actual == expect else "MISMATCH"
        if actual != expect:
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
    """确认原版代码区确实是待替换的日志段（特征字节），避免误改其它版本。"""
    # 原版 IL_01F4 起：ldc.i4.5; ldc.i4.3; newobj StringBuilder...
    head = bytes(data[REGION_OFF:REGION_OFF + 8])
    expect = bytes.fromhex("1B19730800000A13")
    if head != expect:
        print("ERROR: 原版代码区特征不符:", head.hex(), "期望:", expect.hex())
        return False
    return True


def build():
    if not os.path.isfile(ORIG):
        print("ERROR: 缺少原版备份:", ORIG)
        return 1
    digest = sha256(ORIG)
    if digest != EXPECTED_SHA:
        print("ERROR: 原版 DLL 哈希不符，拒绝打补丁")
        print("  实际:", digest)
        print("  期望:", EXPECTED_SHA)
        return 1

    shutil.copyfile(ORIG, OUT)
    with open(OUT, "r+b") as f:
        data = bytearray(f.read())
        print("校验原版:")
        if not verify(data, patched=False) or not verify_original_region(data):
            print("ERROR: 原版校验失败，未写入任何修改")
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
        path = OUT if os.path.isfile(OUT) else ORIG
        print("校验:", path)
        data = open(path, "rb").read()
        return 0 if verify(data, patched=(path == OUT)) else 1
    return build()


if __name__ == "__main__":
    sys.exit(main())
