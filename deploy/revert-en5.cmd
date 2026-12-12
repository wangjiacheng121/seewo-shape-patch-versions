@echo off
chcp 65001 >nul
title 希沃白板5 形状识别补丁 - 回滚
echo ============================================
echo  希沃白板5 形状识别补丁 - 回滚到原版
echo ============================================
echo.
echo 请先关闭希沃白板5，并以管理员权限运行本脚本。
echo.
pause

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0deploy_en5.py" revert
    goto :done
)
where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0deploy_en5.py" revert
    goto :done
)
echo [失败] 未找到 Python，请先安装 Python 3 并加入 PATH。

:done
echo.
pause
