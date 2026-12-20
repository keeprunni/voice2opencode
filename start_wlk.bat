@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%~dp0bin;%PATH%"
".venv\Scripts\wlk.exe" --backend funasr --language zh --host 127.0.0.1 --port 8000
pause
