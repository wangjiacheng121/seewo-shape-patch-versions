# -*- coding: utf-8 -*-
"""
希沃白板5 / 轻白板 配置部署脚本（零第三方依赖）

apply:
  1. 轻白板 EasiNote5C：恢复原版 DLL 与原版配置（默认关闭形状识别）
  2. 白板5 EasiNote5：部署直线识别补丁 DLL，确保默认开启形状识别

revert:
  恢复白板5原版 DLL 与原版配置

用法：
  python -S deploy_en5.py apply
  python -S deploy_en5.py revert
"""
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")

TARGET_5C_DLL = r"C:\Program Files (x86)\Seewo\EasiNote5C\EasiNote5C_1.0.1.9830\Main\Cvte.Paint.Shell.dll"
CFG_5C = os.path.join(os.environ.get("APPDATA", ""), "Seewo", "EasiNote5C", "Data", "Configs.fkv")
TARGET_5_DLL = r"C:\Program Files (x86)\Seewo\EasiNote5\EasiNote5_5.2.4.11451\Main\Cvte.Paint.Shell.dll"
CFG_5 = os.path.join(os.environ.get("APPDATA", ""), "Seewo", "EasiNote5", "Data", "Configs.fkv")

ORIG_5C = os.path.join(BACKUP, "Cvte.Paint.Shell.dll.orig")
CFG_5C_ORIG = os.path.join(BACKUP, "Configs5C.fkv.orig")
PATCHED_5 = os.path.join(HERE, "Cvte.Paint.Shell.dll.en5.v6.patched")


def find_en5_backup(prefix):
    items = [os.path.join(BACKUP, f) for f in os.listdir(BACKUP) if f.startswith(prefix)]
    return max(items, key=os.path.getmtime) if items else None


EN5_DLL_ORIG = find_en5_backup("EasiNote5-Cvte.Paint.Shell.dll.before-en5-")
EN5_CFG_ORIG = find_en5_backup("EasiNote5-Configs.fkv.before-en5-")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def ensure_default_shape(path):
    """确保配置中存在 DefaultPenMode = FastCreateShapeInkRecognizerMode"""
    if not os.path.isfile(path):
        print("  [WARN] 配置不存在:", path)
        return False
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        t = f.read()
    key = "DefaultPenMode\nFastCreateShapeInkRecognizerMode\n>"
    if key in t:
        print("  [OK] 默认开启形状识别已配置")
        return True
    # 移除可能存在的旧 DefaultPenMode 记录
    lines = t.split("\n")
    out, i = [], 0
    while i < len(lines):
        if lines[i].strip() == "DefaultPenMode" and i + 2 < len(lines) and lines[i + 2].strip() == ">":
            i += 3
            continue
        out.append(lines[i]); i += 1
    t = "\n".join(out)
    if t and not t.endswith("\n"):
        t += "\n"
    t += key + "\n"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(t)
    print("  [OK] 已写入默认开启形状识别配置")
    return True


def do_apply():
    print("== 恢复轻白板 EasiNote5C 默认状态 ==")
    for src, dst, desc in [
        (ORIG_5C, TARGET_5C_DLL, "原版 DLL"),
        (CFG_5C_ORIG, CFG_5C, "原版配置（默认关闭形状识别）"),
    ]:
        if not os.path.isfile(src):
            print("  [ERROR] 缺少备份:", src); return 1
        shutil.copyfile(src, dst)
        print("  [OK] 恢复", desc, "->", dst)

    print("\n== 部署白板5 EasiNote5 补丁 ==")
    if not os.path.isfile(PATCHED_5):
        print("  [ERROR] 缺少补丁 DLL:", PATCHED_5); return 1
    if not EN5_DLL_ORIG:
        print("  [ERROR] 缺少白板5原版备份"); return 1
    shutil.copyfile(EN5_DLL_ORIG, os.path.join(BACKUP, "EasiNote5-Cvte.Paint.Shell.dll.current-prev"))
    shutil.copyfile(PATCHED_5, TARGET_5_DLL)
    print("  [OK] 部署补丁 DLL ->", TARGET_5_DLL)
    print("  [OK] SHA256:", sha256(TARGET_5_DLL))
    ensure_default_shape(CFG_5)
    return 0


def do_revert():
    print("== 回滚白板5 ==")
    if not EN5_DLL_ORIG or not EN5_CFG_ORIG:
        print("  [ERROR] 缺少白板5备份"); return 1
    shutil.copyfile(EN5_DLL_ORIG, TARGET_5_DLL)
    shutil.copyfile(EN5_CFG_ORIG, CFG_5)
    print("  [OK] 已恢复白板5原版 DLL 与配置")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply":
        sys.exit(do_apply())
    elif cmd == "revert":
        sys.exit(do_revert())
    else:
        print(__doc__)
        sys.exit(1)
