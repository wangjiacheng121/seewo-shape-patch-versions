@echo off
chcp 65001 >nul
title 希沃轻白板 形状识别补丁 - 一键回滚
echo ============================================
echo  希沃轻白板 形状识别补丁 - 一键回滚
echo ============================================
echo.
echo 请先关闭希沃轻白板！
echo 建议以管理员权限运行。
echo.
pause

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0deploy.py" revert
    goto :done
)
where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0deploy.py" revert
    goto :done
)
echo [失败] 未找到 Python，请先安装 Python 3 并加入 PATH。

:done
echo.
pause
