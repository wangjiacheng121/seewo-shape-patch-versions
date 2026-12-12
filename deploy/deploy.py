# -*- coding: utf-8 -*-
"""
希沃轻白板 形状识别补丁 - 部署 / 回滚（零第三方依赖，仅需 Python 标准库）

运行: python -S deploy.py apply   # 部署补丁 + 开启形状识别笔默认模式
      python -S deploy.py revert  # 回滚到原版

保底：用 -S 运行时完全不加载 site-packages，pip 库缺失/损坏也不影响。

本版补丁：仅替换 Recognize 状态机中 0x5A 字节日志代码区，直线使用原始笔迹点；
三角形/矩形/圆形等 switch 分支完全保持原版。
"""
import hashlib
import os
import shutil
import struct
import sys
import time

from make_patch import REGION_OFF, REGION_LEN, REGION_NEW, PRESERVE, EXPECTED_SHA

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HERE, "backup")
PATCHED = os.path.join(HERE, "Cvte.Paint.Shell.dll.patched")
ORIG = os.path.join(BACKUP, "Cvte.Paint.Shell.dll.orig")

TARGET = r"C:\Program Files (x86)\Seewo\EasiNote5C\EasiNote5C_1.0.1.9830\Main\Cvte.Paint.Shell.dll"
CFG = os.path.join(os.environ.get("APPDATA", ""), "Seewo", "EasiNote5C", "Data", "Configs.fkv")
CFG_ORIG = os.path.join(BACKUP, "Configs5C.fkv.orig")

SHA_PATCHED = "1d75b6c8cf7ca07cbebe529f6a65fef8d6c9ef74014c91f4927ecbdbe592df6c"
SHA_ORIG = EXPECTED_SHA


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fail(msg):
    print("[失败]", msg)
    return 1


def region(data):
    return bytes(data[REGION_OFF:REGION_OFF + REGION_LEN])


def preserve_ok(data):
    return all(bytes(data[off:off + len(exp)]) == exp for off, exp, _ in PRESERVE)


def is_new_patch(data):
    return region(data) == REGION_NEW and preserve_ok(data)


def is_old_patch(data):
    """旧版补丁：改过 case0 跳转/三角形 ShapeType，但没有新的直线代码区。"""
    if region(data) == REGION_NEW:
        return False
    try:
        old_rel = struct.unpack_from("<i", data, 0x3B01D)[0]
    except struct.error:
        return False
    return old_rel in (2, 17) and data[0x3B06D] in (1, 12)


def backup_current(data):
    name = "Cvte.Paint.Shell.dll.before-line-fix-" + time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(BACKUP, name)
    with open(path, "wb") as f:
        f.write(data)
    print("[备份] 当前 DLL 已保存到:", path)
    return path


def set_default_pen_mode():
    """在 Configs.fkv 写入 DefaultPenMode=FastCreateShapeInkRecognizerMode。"""
    if not os.path.isfile(CFG):
        print("[提示] 配置文件不存在，跳过（首次启动后会自动生成，需重新运行本脚本）")
        return True
    with open(CFG, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8", "replace")
    key = "DefaultPenMode"
    value = "FastCreateShapeInkRecognizerMode"
    if (key + "\n") in text:
        print("[跳过] DefaultPenMode 已存在")
        return True
    # Coin 格式: "key\nvalue\n>\n"（> 是记录结束符）
    addition = (key + "\n" + value + "\n>\n").encode("utf-8")
    with open(CFG, "wb") as f:
        f.write(raw if raw.endswith(b"\n") else raw + b"\n")
        f.write(addition)
    print("[完成] 已写入 DefaultPenMode =", value)
    return True


def restore_config():
    if os.path.isfile(CFG_ORIG):
        shutil.copyfile(CFG_ORIG, CFG)
        print("[完成] 配置已还原")
    else:
        print("[失败] 配置备份不存在:", CFG_ORIG)


def apply():
    if not os.path.isfile(PATCHED):
        if not os.path.isfile(ORIG):
            return fail("缺少原版备份与补丁版")
        return fail("缺少补丁版 DLL，请先运行 make_patch.py")
    patch_data = open(PATCHED, "rb").read()
    if not is_new_patch(patch_data):
        return fail("补丁版 DLL 字节校验失败")
    if sha(PATCHED) != SHA_PATCHED:
        print("[警告] 补丁版 DLL 哈希与记录值不同，但字节校验通过，继续部署")
    if not os.path.isfile(TARGET):
        return fail("找不到轻白板 DLL:", TARGET)

    cur_data = open(TARGET, "rb").read()
    if is_new_patch(cur_data):
        print("[跳过] 已是最新版补丁（保留三角形）")
    elif sha(TARGET) == SHA_ORIG:
        backup_current(cur_data)
        shutil.copyfile(PATCHED, TARGET)
        print("[完成] 已部署补丁版 DLL")
    elif is_old_patch(cur_data):
        backup_current(cur_data)
        shutil.copyfile(PATCHED, TARGET)
        print("[完成] 检测到旧版补丁，已升级到最新版（保留三角形）")
    else:
        return fail("目标 DLL 版本未知（哈希/代码区均不匹配），拒绝覆盖。请先关闭轻白板或重新备份。")

    return 0 if set_default_pen_mode() else 1


def revert():
    if not os.path.isfile(ORIG):
        return fail("缺少原版备份:", ORIG)
    if sha(ORIG) != SHA_ORIG:
        return fail("原版备份哈希不符，拒绝回滚")
    shutil.copyfile(ORIG, TARGET)
    print("[完成] 已还原原版 DLL")
    restore_config()
    return 0


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "apply":
        sys.exit(apply())
    elif action == "revert":
        sys.exit(revert())
    else:
        print(__doc__)
        sys.exit(1)
