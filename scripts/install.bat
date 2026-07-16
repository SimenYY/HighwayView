@echo off
REM ============================================================
REM  HighwayView server install script (fully offline)
REM  Deploy package layout:
REM    runtime\        - embeddable Python (pip included)
REM    wheelhouse\     - all wheels (HighwayView + highway_sdk + deps)
REM    app\            - app working dir (.env and db.sqlite3 live here)
REM
REM  Flow:
REM    First run:  generates app\.env and exits (edit USERS_SECRET first)
REM    Second run: installs wheels + runs db migration
REM ============================================================
setlocal EnableDelayedExpansion

set DEPLOY_DIR=%~dp0
set RUNTIME=%DEPLOY_DIR%runtime
set WHEELHOUSE=%DEPLOY_DIR%wheelhouse
set APP_DIR=%DEPLOY_DIR%app
set PYTHON=%RUNTIME%\python.exe

echo ============================================================
echo  HighwayView install (offline)
echo ============================================================

REM --- 0. Environment checks ---
if not exist "%PYTHON%" (
    echo [ERROR] runtime\python.exe not found: %PYTHON%
    echo         Ensure deploy package is complete (runtime dir from pack.bat)
    exit /b 1
)
if not exist "%WHEELHOUSE%" (
    echo [ERROR] wheelhouse dir not found: %WHEELHOUSE%
    exit /b 1
)
if not exist "%APP_DIR%" mkdir "%APP_DIR%"

REM --- 1. Generate .env on first run (exit to force USERS_SECRET change) ---
if not exist "%APP_DIR%\.env" (
    if exist "%APP_DIR%\.env.example" (
        copy "%APP_DIR%\.env.example" "%APP_DIR%\.env" >nul
        echo [OK] Generated %APP_DIR%\.env
        echo.
        echo     !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
        echo     !! Edit .env and change USERS_SECRET to random  !!
        echo     !! Then re-run install.bat to continue install   !!
        echo     !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
        echo.
        exit /b 0
    ) else (
        echo [ERROR] .env.example not found, deploy package incomplete
        exit /b 1
    )
)

REM --- 2. Install wheels (HighwayView + highway_sdk and deps) ---
echo [1/2] Installing wheels...
"%PYTHON%" -m pip install --no-index --find-links="%WHEELHOUSE%" HighwayView highway_sdk
if errorlevel 1 (
    echo [ERROR] Wheel install failed
    echo         Ensure wheelhouse is complete (re-run pack.bat)
    exit /b 1
)

REM --- 3. Database migration (cwd must be app\ so settings can load .env) ---
echo [2/2] Database migration...
cd /d "%APP_DIR%"
"%PYTHON%" -m HighwayView.migrate
if errorlevel 1 (
    echo [ERROR] Database migration failed
    exit /b 1
)

echo.
echo ============================================================
echo  Install done. Run run.bat to start service.
echo  Config: %APP_DIR%\.env
echo  DB:     %APP_DIR%\db.sqlite3
echo ============================================================
endlocal
