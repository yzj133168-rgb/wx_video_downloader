@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0"

echo.
echo ============================================
echo    WeChat Video Downloader Builder
echo ============================================
echo.
echo This will create the EXE file on your computer.
echo It takes 5-10 minutes and needs internet.
echo Please disable antivirus temporarily if needed.
echo.

echo [1/4] Checking Python ...
python --version >nul 2>&1
if !errorlevel! neq 0 (
    echo.
    echo [ERROR] Python not found!
    echo   Install Python 3.10+ from https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)
python --version

echo.
echo [2/4] Installing dependencies ...
pip install pyinstaller --quiet 2>nul
pip install mitmproxy requests m3u8 pycryptodome --quiet 2>nul
echo   Done.

echo.
echo [3/4] Cleaning old builds ...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo.
echo [4/4] Building EXE ...
echo   (this will take several minutes) ...
echo.

pyinstaller --clean --noconfirm --onefile --noconsole --uac-admin --name "WechatVideoDownloader" --icon "app_icon.ico" --add-data "app_icon.ico;." --hidden-import mitmproxy --hidden-import mitmproxy.http --hidden-import mitmproxy.options --hidden-import mitmproxy.master --hidden-import mitmproxy.addons --hidden-import mitmproxy.addons.default --hidden-import mitmproxy.addons.termlog --hidden-import mitmproxy.addons.proxyserver --hidden-import mitmproxy.proxy --hidden-import mitmproxy.proxy.server --hidden-import mitmproxy.connections --hidden-import mitmproxy.flow --hidden-import mitmproxy.tools --hidden-import mitmproxy.tools._main --hidden-import mitmproxy.version --hidden-import mitmproxy.certs --hidden-import mitmproxy.utils --hidden-import mitmproxy.ctx --hidden-import mitmproxy.log --hidden-import wsproto --hidden-import h11 --hidden-import h2 --hidden-import tornado --hidden-import ldap3 --hidden-import passlib --hidden-import ruamel.yaml --hidden-import sortedcontainers --hidden-import aioquic --hidden-import kaitaistruct --hidden-import Brotli --hidden-import zstandard --hidden-import msgpack --hidden-import pyperclip --hidden-import publicsuffix2 --hidden-import m3u8 --hidden-import Crypto --hidden-import Crypto.Cipher --hidden-import Crypto.Cipher.AES --hidden-import requests gui.py

echo.

if exist "dist\WechatVideoDownloader.exe" (
    echo ============================================
    echo   SUCCESS!
    echo.
    echo   EXE: dist\WechatVideoDownloader.exe
    echo.
    echo   Usage:
    echo     1. Copy EXE to Desktop
    echo     2. Right-click -> Run as Administrator
    echo     3. Click Start Proxy, then play video in WeChat
    echo ============================================
    echo.
    start "" "dist"
) else (
    echo.
    echo [ERROR] Build failed.
    echo   Common causes:
    echo     1. Antivirus blocked it - disable and retry
    echo     2. Disk full - need ~2GB free
    echo     3. Network issue - pip install failed
    echo.
)

pause

