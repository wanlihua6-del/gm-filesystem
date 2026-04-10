@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
cls
echo ============================================================
echo   GM Secure File System - Quick Start (1 server + 2 clients)
echo ============================================================
echo.
echo [1/3] Starting server...
start "GMFS-Server" cmd /k "cd /d ""%~dp0"" ^& python run_server.py"

echo [wait 2s for server init...]
timeout /t 2 /nobreak >nul

echo [2/3] Starting client A...
start "" explorer.exe "%~dp0run_client.py"

echo [3/3] Starting client B...
start "" explorer.exe "%~dp0run_client.py"

echo.
echo All windows launched.
echo You can close this launcher window now.
endlocal
exit /b 0
