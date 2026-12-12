# -*- coding: utf-8 -*-
"""
归档仓库目录准备工具：把归档内容还原成各脚本期望的原始目录布局。

原项目里所有脚本（make_patch*.py / deploy*.py / 分析脚本）都在同一目录，
原版 DLL 在该目录的 backup/ 下，补丁 DLL 在该目录根。prepare.py 忠实复刻
这个布局到 workspace/，使所有脚本开箱即用：

  workspace/
    make_patch*.py, deploy*.py, analyze*.py, dump*.py, ...   (全部脚本平铺)
    Cvte.Paint.Shell.dll*.patched                            (各版本补丁)
    backup/
      Cvte.Paint.Shell.dll.orig                              (轻白板原版)
      EasiNote5-Cvte.Paint.Shell.dll.before-en5-...          (白板5原版)
      Configs*.fkv.orig ...                                  (配置备份，若归档含)

用法：python prepare.py

注意：原版 DLL 来自希沃软件，版权归原作者；仅用于个人学习与备份研究。
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "workspace")

EN5_NAME = "EasiNote5-Cvte.Paint.Shell.dll.before-en5-20261203-214146"
LIGHT_NAME = "Cvte.Paint.Shell.dll.orig"


def cp(src, dst, desc):
    if not os.path.isfile(src):
        print("  [警告] 缺少", desc, ":", src)
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    print("  [OK]", desc)
    return True


def copy_py_from(src_dir, desc):
    n = 0
    if os.path.isdir(src_dir):
        for f in sorted(os.listdir(src_dir)):
            if f.endswith(".py"):
                if cp(os.path.join(src_dir, f), os.path.join(WORK, f), desc + " " + f):
                    n += 1
    return n


def main():
    print("== 生成 workspace 目录（复刻原项目布局） ==")
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK, exist_ok=True)

    # 1) 全部脚本平铺到 workspace 根
    copy_py_from(os.path.join(HERE, "generators"), "生成脚本")
    copy_py_from(os.path.join(HERE, "deploy"), "部署脚本")
    copy_py_from(os.path.join(HERE, "analysis"), "分析脚本")

    # 2) 原版 DLL -> workspace/backup/（脚本期望的文件名）
    cp(os.path.join(HERE, "backups", "light-original.Cvte.Paint.Shell.dll"),
       os.path.join(WORK, "backup", LIGHT_NAME), "轻白板原版 DLL")
    cp(os.path.join(HERE, "backups", "en5-original.Cvte.Paint.Shell.dll"),
       os.path.join(WORK, "backup", EN5_NAME), "白板5原版 DLL")

    # 3) 配置备份（若归档含在 backups/configs/）
    cfg_dir = os.path.join(HERE, "backups", "configs")
    if os.path.isdir(cfg_dir):
        for f in sorted(os.listdir(cfg_dir)):
            cp(os.path.join(cfg_dir, f), os.path.join(WORK, "backup", f), "配置备份 " + f)

    # 4) 各版本补丁 DLL -> workspace 根
    src_builds = os.path.join(HERE, "builds")
    for f in sorted(os.listdir(src_builds)):
        if f.endswith(".patched"):
            cp(os.path.join(src_builds, f), os.path.join(WORK, f), "补丁 " + f)

    # 5) .cmd 包装（若归档含）
    for f in sorted(os.listdir(os.path.join(HERE, "deploy"))):
        if f.endswith(".cmd"):
            cp(os.path.join(HERE, "deploy", f), os.path.join(WORK, f), "cmd " + f)

    print("\n完成: workspace 已生成:", WORK)
    print("  重新生成示例:  cd workspace && python -S make_patch_en5_v6.py")
    print("  部署示例:      cd workspace && python -S deploy_en5.py apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
