@echo off
title Smart Helmet Desktop App
echo ================================================================
echo   SMART HELMET - DESKTOP APP LAUNCHER
echo   Opens the dashboard in a clean standalone app window
echo ================================================================
echo.

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    py -m venv .venv
    if errorlevel 1 python -m venv .venv
)

echo [2/3] Checking dependencies...
call ".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet

echo [3/3] Launching Smart Helmet Desktop App...
start "Smart Helmet Server" /MIN ".venv\Scripts\python.exe" app.py

timeout /t 2 /nobreak > nul

rem Open in borderless desktop app mode using Microsoft Edge or Chrome if available
where msedge >nul 2>nul
if %errorlevel%==0 (
    start "" msedge --app=http://127.0.0.1:5000 --window-size=1360,820
    exit /b 0
)

where chrome >nul 2>nul
if %errorlevel%==0 (
    start "" chrome --app=http://127.0.0.1:5000 --window-size=1360,820
    exit /b 0
)

if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (
    start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" --app=http://127.0.0.1:5000 --window-size=1360,820
    exit /b 0
)

if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
    start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --app=http://127.0.0.1:5000 --window-size=1360,820
    exit /b 0
)

start "" http://127.0.0.1:5000
