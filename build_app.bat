@echo off
setlocal enabledelayedexpansion

echo ============================================================
echo   🤖 SSV AUTOMATION - HE THONG DONG GOI UNG DUNG 🤖
echo ============================================================
echo.

:: 0. Tu dong tim va them thu muc Scripts vao PATH
echo [STEP 0] Cap nhat moi truong he thong...
for /f "delims=" %%i in ('python -c "import sys; import os; print(os.path.join(os.path.dirname(sys.executable), 'Scripts'))"') do set SCRIPTS_PATH=%%i
set PATH=!SCRIPTS_PATH!;%PATH%

:: 1. Kiem tra va cai dat PyInstaller
echo [STEP 1] Kiem tra cong cu PyInstaller...
pyinstaller --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Lenh 'pyinstaller' khong nhan dien duoc, thu kiem tra python -m...
    python -m pyinstaller --version >nul 2>&1
    if %errorlevel% neq 0 (
        echo [INFO] Chua co PyInstaller, dang tien hanh cai dat...
        pip install pyinstaller
    )
    set PYCMD=python -m pyinstaller
) else (
    echo [OK] PyInstaller da san sang.
    set PYCMD=pyinstaller
)

:: 2. Lay duong dan thu vien CustomTkinter (De copy assets cua no)
echo [STEP 2] Dang tim vi tri thu vien CustomTkinter...
for /f "delims=" %%i in ('python -c "import customtkinter; import os; print(os.path.dirname(customtkinter.__file__))"') do set CTK_PATH=%%i
echo [INFO] Vi tri: %CTK_PATH%

:: 3. Chay lenh Build
echo [STEP 3] Bat dau qua trinh build (One File Mode)...
echo [WAIT] Vui long doi trong giay lat...

%PYCMD% --noconfirm --onefile --windowed ^
    --name "SSV Automation" ^
    --icon "app_icon.ico" ^
    --add-data "app_icon.ico;." ^
    --add-data "profiles;profiles" ^
    --add-data "form;form" ^
    --add-data "resources;resources" ^
    --add-data "setup;setup" ^
    --add-data "%CTK_PATH%;customtkinter" ^
    --clean ^
    "main.py"

if %errorlevel% equ 0 (
    echo.
    echo ============================================================
    echo   🎉 CHUC MUNG DAI CA! BUILD THANH CONG! 🎉
    echo ============================================================
    echo [KET QUA] File .exe dang cho dai ca tai: \dist\SSV Automation.exe
    echo.
) else (
    echo.
    echo [LOI] Co loi xay ra trong qua trinh build.
)

pause
