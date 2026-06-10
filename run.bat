@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"

echo.
echo ============================================
echo    WeChat Video Downloader v1.0
echo ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found!
    echo   Install Python 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [1/2] Checking dependencies ...
pip install mitmproxy requests m3u8 pycryptodome --quiet 2>nul
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies
    pause
    exit /b 1
)

echo [2/2] Starting GUI ...
echo.
start "" pythonw gui.py

if errorlevel 1 (
    echo [ERROR] Failed to start GUI
    echo   Try: python gui.py
    pause
)

