@echo off
chcp 65001 >nul
cls
echo ============================================================
echo   国密安全文件传输系统 - 客户端
echo ============================================================
echo.
echo [正在以桌面权限启动图形界面客户端...]
echo.
start "" explorer.exe "%~dp0run_client.py"
echo 客户端已通过 Explorer 启动，可从桌面拖拽文件。
exit /b 0