@echo off
chcp 65001 >nul
title 希沃白板5 形状识别补丁 - 部署
echo ============================================
echo  希沃白板5 形状识别补丁 - 部署 (默认 v6)
echo ============================================
echo.
echo 部署前请确认：
echo   1. 已关闭希沃白板5 与轻白板
echo   2. 已以管理员权限运行本脚本
echo   3. backup 目录内有白板5原版 DLL（运行 prepare.py 生成）
echo.
pause

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0deploy_en5.py" apply
    goto :done
)
where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0deploy_en5.py" apply
    goto :done
)
echo [失败] 未找到 Python，请先安装 Python 3 并加入 PATH。

:done
echo.
pause
