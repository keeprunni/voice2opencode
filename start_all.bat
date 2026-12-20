@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%~dp0bin;%PATH%"
start "wlk-asr" /min cmd /c ".venv\\Scripts\\wlk.exe" --backend funasr --language zh --host 127.0.0.1 --port 8000
ping -n 15 127.0.0.1 >nul
start "voice2oc" /min cmd /c ".venv\\Scripts\\python.exe" voice2oc.py
