@echo off
chcp 65001 >nul
title SSV Automation Tool

echo =========================================
echo   SSV AUTOMATION TOOL
echo   Author: Luong Tuan Long / 700031
echo =========================================
echo.

cd /d "%~dp0"
echo [INFO] Thu muc: %~dp0
echo.

python --version
if errorlevel 1 (
    echo [ERROR] Khong tim thay Python!
    pause & exit /b 1
)

if not exist "main.py" (
    echo [ERROR] Khong tim thay main.py trong: %~dp0
    pause & exit /b 1
)

echo [INFO] Kiem tra thu vien...
python -c "import customtkinter" 2>nul || goto :install
python -c "import PIL" 2>nul || goto :install
python -c "import pyautogui" 2>nul || goto :install
python -c "import pynput" 2>nul || goto :install
python -c "import keyboard" 2>nul || goto :install
python -c "import pandas" 2>nul || goto :install
python -c "import openpyxl" 2>nul || goto :install
python -c "import numpy" 2>nul || goto :install
python -c "import psutil" 2>nul || goto :install
python -c "import pystray" 2>nul || goto :install
python -c "import uiautomation" 2>nul || goto :install
python -c "import win32gui" 2>nul || goto :install
goto :run

:install
echo [INFO] Thieu thu vien - Dang cai dat...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Cai dat that bai. Chay thu cong: pip install -r requirements.txt
    pause & exit /b 1
)
echo [OK] Cai xong!

:run
echo [OK] Khoi dong SSV Automation Tool...
echo.
python main.py 2>&1
if errorlevel 1 (
    echo.
    echo [ERROR] Chuong trinh bi loi - Xem file: ssv_automation.log
    pause
)
