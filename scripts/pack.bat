@echo off
chcp 65001 >nul
REM ============================================================
REM  HighwayView 打包脚本（在开发机运行，支持离线部署）
REM  输出: dist\HighwayView-deploy.zip
REM  包含: 平台源码 + highway_sdk 源码 + wheelhouse(所有依赖wheel) + requirements.txt + 部署脚本
REM ============================================================
setlocal
set PROJECT_DIR=%~dp0..
set SDK_DIR=%PROJECT_DIR%\..\highway_sdk
set OUTPUT=%PROJECT_DIR%\dist\HighwayView-deploy
set WHEELHOUSE=%OUTPUT%\wheelhouse

echo 正在打包 HighwayView 部署文件（离线模式）...

if exist "%OUTPUT%" rmdir /s /q "%OUTPUT%"
mkdir "%OUTPUT%"
mkdir "%WHEELHOUSE%"

echo [1/5] 复制平台源码...
robocopy "%PROJECT_DIR%" "%OUTPUT%\HighwayView" /E /XD .venv .git __pycache__ .pytest_cache .ruff_cache .mypy_cache .idea .vscode .trae .claude .qoder .deprecated .github dist /XF db.sqlite3 db.sqlite3-shm db.sqlite3-wal test.db *.pyc .env >nul 2>&1

echo [2/5] 复制 highway_sdk 源码...
robocopy "%SDK_DIR%" "%OUTPUT%\highway_sdk" /E /XD .venv .git __pycache__ .pytest_cache .ruff_cache .mypy_cache .idea .vscode .trae .claude .qoder .deprecated .github dist docs highway_sdk.egg-info /XF *.pyc >nul 2>&1

echo [3/5] 生成 requirements.txt 并下载依赖 wheel...
cd /d "%PROJECT_DIR%"
uv pip freeze --exclude-editable > "%OUTPUT%\requirements.txt"
if errorlevel 1 (
    echo [错误] 生成 requirements.txt 失败
    exit /b 1
)

python -m pip download -r "%OUTPUT%\requirements.txt" -d "%WHEELHOUSE%" --no-deps
if errorlevel 1 (
    echo [警告] 依赖 wheel 下载失败，离线部署可能受影响
)

echo [4/5] 复制部署脚本和配置模板...
copy "%PROJECT_DIR%\scripts\install.bat" "%OUTPUT%\" >nul
copy "%PROJECT_DIR%\scripts\run.bat" "%OUTPUT%\" >nul
copy "%PROJECT_DIR%\.env.example" "%OUTPUT%\" >nul

echo [5/5] 压缩为 zip...
if exist "%PROJECT_DIR%\dist\HighwayView-deploy.zip" del "%PROJECT_DIR%\dist\HighwayView-deploy.zip"
powershell -Command "Compress-Archive -Path '%OUTPUT%\*' -DestinationPath '%PROJECT_DIR%\dist\HighwayView-deploy.zip' -Force"

echo.
echo ============================================================
echo  打包完成: dist\HighwayView-deploy.zip
echo  将此文件复制到服务器解压，运行 install.bat
echo  注意: 包含 wheelhouse 目录，支持完全离线部署
echo ============================================================
endlocal
