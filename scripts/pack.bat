@echo off
REM ============================================================
REM  HighwayView offline deployment packager (run on dev machine)
REM  Output: dist\HighwayView-deploy.zip
REM  Contains: embeddable Python + all wheels + deploy scripts
REM  Target server needs nothing preinstalled.
REM
REM  Prerequisites:
REM    - uv installed and in PATH
REM    - current venv already uv-synced (highway_sdk editable installed)
REM    - internet access to python.org and pypi.org
REM
REM  Config:
REM    - PY_VERSION: embeddable Python version (use a 3.13.x release)
REM ============================================================
setlocal EnableDelayedExpansion

REM --- Config ---
set PY_VERSION=3.13.5
set PROJECT_DIR=%~dp0..
set SDK_DIR=%PROJECT_DIR%\..\highway_sdk
set OUTPUT=%PROJECT_DIR%\dist\HighwayView-deploy
set WHEELHOUSE=%OUTPUT%\wheelhouse
set RUNTIME=%OUTPUT%\runtime
set APP_DIR=%OUTPUT%\app

REM Parse Python major.minor (to locate the _pth file name)
for /f "tokens=1,2 delims=." %%a in ("%PY_VERSION%") do (
    set PY_MAJOR=%%a
    set PY_MINOR=%%b
)
set PY_TAG=%PY_MAJOR%%PY_MINOR%
set EMBED_URL=https://www.python.org/ftp/python/%PY_VERSION%/python-%PY_VERSION%-embed-amd64.zip
set GETPIP_URL=https://bootstrap.pypa.io/get-pip.py

echo ============================================================
echo  HighwayView offline packaging (Python %PY_VERSION%)
echo ============================================================

REM --- 0. Clean previous output ---
echo [0/8] Cleaning previous output...
if exist "%OUTPUT%" rmdir /s /q "%OUTPUT%"
mkdir "%WHEELHOUSE%" 2>nul
mkdir "%RUNTIME%" 2>nul
mkdir "%APP_DIR%" 2>nul

REM --- 1. Build HighwayView wheel ---
echo [1/8] Building HighwayView wheel...
cd /d "%PROJECT_DIR%"
uv build --wheel --out-dir build
if errorlevel 1 (
    echo [ERROR] HighwayView wheel build failed
    exit /b 1
)
copy /Y build\HighwayView-*.whl "%WHEELHOUSE%\" >nul
if exist "%PROJECT_DIR%\build" rmdir /s /q "%PROJECT_DIR%\build"

REM --- 2. Build highway_sdk wheel ---
REM    Copy source into project dir first, because TRAE sandbox may block
REM    writes outside the project dir (build/ created by uv build).
echo [2/8] Building highway_sdk wheel...
if not exist "%SDK_DIR%\pyproject.toml" (
    echo [ERROR] highway_sdk not found: %SDK_DIR%
    exit /b 1
)
set SDK_BUILD_SRC=%PROJECT_DIR%\build_sdk_src
if exist "%SDK_BUILD_SRC%" rmdir /s /q "%SDK_BUILD_SRC%"
xcopy "%SDK_DIR%" "%SDK_BUILD_SRC%\" /E /I /Q /XD .venv .git __pycache__ .pytest_cache .ruff_cache .mypy_cache .idea .vscode .trae .claude .qoder build dist docs highway_sdk.egg-info /XF *.pyc >nul 2>&1
cd /d "%SDK_BUILD_SRC%"
uv build --wheel --out-dir build
if errorlevel 1 (
    echo [ERROR] highway_sdk wheel build failed
    exit /b 1
)
copy /Y build\highway_sdk-*.whl "%WHEELHOUSE%\" >nul
cd /d "%PROJECT_DIR%"
rmdir /s /q "%SDK_BUILD_SRC%"

REM --- 3. Export third-party dependency list (exclude editable local packages) ---
echo [3/8] Exporting dependency list...
uv pip freeze --exclude-editable > "%OUTPUT%\requirements.txt"
if errorlevel 1 (
    echo [ERROR] uv pip freeze failed
    exit /b 1
)

REM --- 4. Download third-party dependency wheels ---
echo [4/8] Downloading third-party wheels...
python -m pip download -r "%OUTPUT%\requirements.txt" -d "%WHEELHOUSE%" --no-deps --prefer-binary
if errorlevel 1 (
    echo [WARN] Some dependencies failed to download, check output above
)

REM --- 5. Download bootstrap tools (pip/setuptools/wheel for embeddable Python) ---
echo [5/8] Downloading bootstrap tools...
python -m pip download pip setuptools wheel -d "%WHEELHOUSE%" --prefer-binary
if errorlevel 1 (
    echo [ERROR] Bootstrap tools download failed
    exit /b 1
)

REM --- 6. Download and prepare embeddable Python ---
echo [6/8] Preparing embeddable Python (%PY_VERSION%)...
set EMBED_ZIP=%TEMP%\python-%PY_VERSION%-embed.zip
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri '%EMBED_URL%' -OutFile '%EMBED_ZIP%' -UseBasicParsing } catch { Write-Host '[ERROR] ' $_.Exception.Message; exit 1 }"
if errorlevel 1 (
    echo [ERROR] Failed to download embeddable Python
    echo        URL: %EMBED_URL%
    echo        Check PY_VERSION=%PY_VERSION% exists, or download manually to %EMBED_ZIP%
    exit /b 1
)
powershell -NoProfile -Command "Expand-Archive -Path '%EMBED_ZIP%' -DestinationPath '%RUNTIME%' -Force"
del "%EMBED_ZIP%" 2>nul

REM Enable site (otherwise pip-installed packages won't be imported)
set PTH_FILE=%RUNTIME%\python%PY_TAG%._pth
if not exist "%PTH_FILE%" (
    echo [ERROR] Not found: %PTH_FILE%
    echo        Python version mismatch with PY_TAG=%PY_TAG%, check PY_VERSION
    exit /b 1
)
powershell -NoProfile -Command "(Get-Content '%PTH_FILE%') -replace '^#import site', 'import site' | Set-Content '%PTH_FILE%'"

REM Bootstrap pip (offline, from wheelhouse)
set GETPIP=%RUNTIME%\get-pip.py
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri '%GETPIP_URL%' -OutFile '%GETPIP%' -UseBasicParsing } catch { Write-Host '[ERROR] ' $_.Exception.Message; exit 1 }"
if errorlevel 1 (
    echo [ERROR] Failed to download get-pip.py
    exit /b 1
)
echo      Bootstrapping pip into runtime...
"%RUNTIME%\python.exe" "%GETPIP%" --no-index --find-links="%WHEELHOUSE%"
if errorlevel 1 (
    echo [ERROR] pip bootstrap failed
    exit /b 1
)
del "%GETPIP%" 2>nul

REM --- 7. Copy deploy scripts and config ---
echo [7/8] Copying deploy scripts...
copy /Y "%PROJECT_DIR%\scripts\install.bat" "%OUTPUT%\" >nul
copy /Y "%PROJECT_DIR%\scripts\run.bat" "%OUTPUT%\" >nul
copy /Y "%PROJECT_DIR%\.env.example" "%APP_DIR%\.env.example" >nul

REM Generate VERSION metadata
> "%OUTPUT%\VERSION" (
    echo HighwayView deployment package
    echo Python runtime: %PY_VERSION% embeddable
    echo Build time: %date% %time%
    echo Packager: pack.bat
)

REM --- 8. Compress to zip ---
echo [8/8] Compressing to zip...
REM Wait 2s for file handles to release (python.exe just finished pip bootstrap)
ping 127.0.0.1 -n 3 >nul
if exist "%PROJECT_DIR%\dist\HighwayView-deploy.zip" del "%PROJECT_DIR%\dist\HighwayView-deploy.zip"
powershell -NoProfile -Command "Compress-Archive -Path '%OUTPUT%\*' -DestinationPath '%PROJECT_DIR%\dist\HighwayView-deploy.zip' -Force"

echo.
echo ============================================================
echo  Done: dist\HighwayView-deploy.zip
echo.
echo  Deploy steps:
echo    1. Copy zip to target Windows server
echo    2. Extract to any dir (e.g. D:\HighwayView-deploy)
echo    3. Run install.bat (first run generates .env and exits,
echo       edit USERS_SECRET then run install.bat again)
echo    4. Run run.bat to start service
echo.
echo  Server needs no Python/uv/pip preinstalled, fully offline.
echo ============================================================
endlocal
