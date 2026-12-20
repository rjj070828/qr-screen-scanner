@echo off
chcp 65001 >nul
title 桌面二维码实时识别器
cd /d "%~dp0"

echo ============================================
echo   桌面二维码实时识别器 - 启动中
echo ============================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [错误] 没有检测到 Python。
    echo 请先到 python.org 下载安装 Python 3.9 以上版本，
    echo 安装时务必勾选 "Add Python to PATH"，然后重新运行本文件。
    echo.
    pause
    exit /b
)

echo [1/2] 检查依赖（首次运行需要联网安装，约 1 分钟）...
python -m pip install --disable-pip-version-check -q mss pillow opencv-python pyzbar
if errorlevel 1 (
    echo [提示] 部分依赖安装失败，程序会尝试用已有模块运行。
)

echo [2/2] 启动程序...
python "二维码识别器.py"
if errorlevel 1 (
    echo.
    echo 程序异常退出，请把上面的报错信息截图反馈。
    pause
)
