@echo off
chcp 65001 >nul
REM ============================================================
REM  HighwayView 打包脚本（在开发机运行）
REM  输出: dist\HighwayView-deploy.zip
REM ============================================================
setlocal
set PROJECT_DIR=%~dp0..
set SDK_DIR=%PROJECT_DIR%\..\highway_sdk
set OUTPUT=%PROJECT_DIR%\dist\HighwayView-deploy

echo 正在打包 HighwayView 部署文件...

if exist "%OUTPUT%" rmdir /s /q "%OUTPUT%"
mkdir "%OUTPUT%"

echo [1/4] 复制平台源码...
robocopy "%PROJECT_DIR%" "%OUTPUT%\HighwayView" /E /XD .venv .git __pycache__ .pytest_cache .ruff_cache .mypy_cache .idea .vscode .trae .claude .qoder .deprecated .github dist /XF db.sqlite3 db.sqlite3-shm db.sqlite3-wal test.db *.pyc .env >nul 2>&1

echo [2/4] 复制 highway_sdk 源码...
robocopy "%SDK_DIR%" "%OUTPUT%\highway_sdk" /E /XD .venv .git __pycache__ .pytest_cache .ruff_cache .mypy_cache .idea .vscode .trae .claude .qoder .deprecated .github dist docs highway_sdk.egg-info /XF *.pyc >nul 2>&1

echo [3/4] 复制部署脚本和配置模板...
copy "%PROJECT_DIR%\scripts\install.bat" "%OUTPUT%\" >nul
copy "%PROJECT_DIR%\scripts\run.bat" "%OUTPUT%\" >nul
copy "%PROJECT_DIR%\.env.example" "%OUTPUT%\" >nul

echo [4/4] 压缩为 zip...
if exist "%PROJECT_DIR%\dist\HighwayView-deploy.zip" del "%PROJECT_DIR%\dist\HighwayView-deploy.zip"
powershell -Command "Compress-Archive -Path '%OUTPUT%\*' -DestinationPath '%PROJECT_DIR%\dist\HighwayView-deploy.zip' -Force"

echo.
echo ============================================================
echo  打包完成: dist\HighwayView-deploy.zip
echo  将此文件复制到服务器解压，运行 install.bat
echo ============================================================
endlocal
