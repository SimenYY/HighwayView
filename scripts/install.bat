@echo off
chcp 65001 >nul
REM ============================================================
REM  HighwayView 服务器安装脚本（支持离线部署）
REM  前置: Python 3.12+ 已安装，uv 已安装
REM  uv 安装: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
REM  离线模式: 自动检测 wheelhouse 目录，存在则离线安装
REM ============================================================
setlocal
set DEPLOY_DIR=%~dp0
set APP_DIR=%DEPLOY_DIR%HighwayView
set SDK_DIR=%DEPLOY_DIR%highway_sdk
set WHEELHOUSE=%DEPLOY_DIR%wheelhouse

echo ============================================================
echo  HighwayView 安装脚本（离线模式支持）
echo ============================================================

where uv >nul 2>&1
if errorlevel 1 (
    echo [错误] uv 未安装
    echo 请先运行: powershell -c "irm https://astral.sh/uv/install.ps1 ^| iex"
    exit /b 1
)

if not exist "%APP_DIR%" (
    echo [错误] 未找到 HighwayView 目录: %APP_DIR%
    exit /b 1
)

if not exist "%APP_DIR%\.env" (
    copy "%DEPLOY_DIR%\.env.example" "%APP_DIR%\.env" >nul
    echo [OK] 已从模板创建 .env
    echo      请编辑 %APP_DIR%\.env 修改配置后重新运行
    echo      特别是 USERS_SECRET 需改为随机字符串
    exit /b 0
)

echo.
if exist "%WHEELHOUSE%" (
    echo [检测] 发现 wheelhouse 目录，使用离线模式安装
    set OFFLINE_MODE=1
) else (
    echo [检测] 未发现 wheelhouse 目录，使用在线模式安装
    set OFFLINE_MODE=0
)

echo.
echo [1/3] 安装平台依赖...
cd /d "%APP_DIR%"

if %OFFLINE_MODE% equ 1 (
    uv pip install --no-index --find-links="%WHEELHOUSE%" -r "%DEPLOY_DIR%requirements.txt" --no-build-isolation
) else (
    uv sync --locked --no-dev
)

if errorlevel 1 (
    echo [错误] 依赖安装失败
    if %OFFLINE_MODE% equ 1 (
        echo        离线安装失败，请确认 wheelhouse 包含所有依赖
        echo        或删除 wheelhouse 目录使用在线模式
    )
    exit /b 1
)

echo.
echo [2/3] 安装 highway_sdk...
if %OFFLINE_MODE% equ 1 (
    uv pip install "%SDK_DIR%" --no-build-isolation
) else (
    uv pip install "%SDK_DIR%"
)

if errorlevel 1 (
    echo [错误] highway_sdk 安装失败
    exit /b 1
)

echo.
echo [3/3] 初始化数据库...
uv run alembic upgrade head
if errorlevel 1 (
    echo [错误] 数据库初始化失败
    exit /b 1
)

echo.
echo ============================================================
echo  安装完成！
echo  运行 run.bat 启动服务
echo ============================================================
endlocal
