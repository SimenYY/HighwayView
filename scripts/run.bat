@echo off
chcp 65001 >nul
REM ============================================================
REM  HighwayView 服务器启动脚本
REM  直接前台运行，Ctrl+C 停止
REM  如需后台运行/开机自启，建议用 NSSM 注册为 Windows 服务:
REM    nssm install HighwayView "uv.exe" run python -m HighwayView
REM ============================================================
setlocal
set APP_DIR=%~dp0HighwayView

cd /d "%APP_DIR%"
echo 启动 HighwayView (端口见 .env)...
uv run python -m HighwayView
endlocal
