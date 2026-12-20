@echo off
title Smart Helmet - Build Standalone Windows EXE
echo ================================================================
echo   SMART HELMET - CONVERT TO STANDALONE WINDOWS .EXE
echo ================================================================
echo.

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -m venv .venv
    if errorlevel 1 python -m venv .venv
)

echo [1/3] Installing Flask and PyInstaller...
call ".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller --quiet

echo [2/3] Building SmartHelmetApp.exe (takes 1-2 minutes)...
call ".venv\Scripts\python.exe" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --name "SmartHelmetApp" ^
    --add-data "templates;templates" ^
    --add-data "static;static" ^
    app.py

echo.
if exist "dist\SmartHelmetApp.exe" (
    echo [3/3] SUCCESS! Executable created at:
    echo       %cd%\dist\SmartHelmetApp.exe
) else (
    echo [ERROR] Build failed. Check the messages above.
)
echo.
pause
