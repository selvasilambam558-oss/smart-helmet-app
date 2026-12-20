@echo off
title Smart Helmet - Helmet and Strap Detection System
echo ================================================================
echo   SMART HELMET - HELMET AND STRAP DETECTION SYSTEM
echo   Final Year College Project (Software Simulation Only)
echo ================================================================
echo.

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    py -m venv .venv
    if errorlevel 1 (
        python -m venv .venv
    )
)

echo [2/3] Checking dependencies...
call ".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet

echo [3/3] Starting Flask simulation server at http://127.0.0.1:5000 ...
echo Press CTRL+C in this window to stop the server.
echo.
start "" http://127.0.0.1:5000
call ".venv\Scripts\python.exe" app.py
pause
