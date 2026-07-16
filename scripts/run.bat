@echo off
REM ============================================================
REM  HighwayView server start script (foreground, Ctrl+C to stop)
REM  Prerequisite: install.bat completed
REM
REM  For production, register as Windows service via NSSM
REM  (see comments at bottom)
REM ============================================================
setlocal

set DEPLOY_DIR=%~dp0
set RUNTIME=%DEPLOY_DIR%runtime
set APP_DIR=%DEPLOY_DIR%app
set PYTHON=%RUNTIME%\python.exe

if not exist "%PYTHON%" (
    echo [ERROR] runtime\python.exe not found: %PYTHON%
    echo         Run install.bat first
    exit /b 1
)
if not exist "%APP_DIR%\.env" (
    echo [ERROR] app\.env not found, run install.bat first
    exit /b 1
)

cd /d "%APP_DIR%"
echo Starting HighwayView (port in .env, default 8000)...
echo Working dir: %CD%
echo Press Ctrl+C to stop
echo.
"%PYTHON%" -m HighwayView

REM ============================================================
REM  Register as Windows service (auto-start / restart on crash),
REM  requires NSSM:
REM    nssm install HighwayView "%PYTHON%" "-m HighwayView"
REM    nssm set HighwayView AppDirectory "%APP_DIR%"
REM    nssm set HighwayView AppExit Default Restart
REM    nssm start HighwayView
REM
REM  Remove service:
REM    nssm remove HighwayView confirm
REM ============================================================
endlocal
