# HighwayView

本项目使用 fastapi_template 生成。

## Windows 快速启动

### 1. 环境准备

#### 安装 Python 3.12+

从 [Python 官网](https://www.python.org/downloads/) 下载并安装 Python 3.12 或更高版本（`pyproject.toml` 要求 `>=3.12`）。

安装时勾选 **"Add Python to PATH"**。

验证安装：

```powershell
python --version
```

#### 安装 uv

uv 是现代化的 Python 包管理工具，比 pip 更快。

```powershell
# 使用 pip 安装
pip install uv

# 或使用官方安装脚本
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

验证安装：

```powershell
uv --version
```

#### 安装 Git（可选）

如果需要从 Git 仓库克隆项目：

```powershell
winget install Git.Git
```

### 2. 获取项目

```powershell
# 方式一：从 Git 仓库克隆
git clone <repository-url>
cd HighwayView

# 方式二：直接使用本地项目
cd path\to\HighwayView
```

### 3. 安装依赖

```powershell
# 同步安装所有依赖
uv sync --locked
```

首次运行会自动创建虚拟环境（`.venv` 目录）并安装所有依赖。

### 4. 初始化数据库

```powershell
# 运行数据库迁移
uv run alembic upgrade head
```

### 5. 启动服务

```powershell
uv run -m HighwayView
```

服务启动后，访问：

- **Web 界面**：http://127.0.0.1:8000
- **API 文档**：http://127.0.0.1:8000/api/docs

### 6. 开发模式启动

开发时可以使用热重载：

```powershell
uv run uvicorn HighwayView.web.application:get_app --host 127.0.0.1 --port 8000 --factory --reload
```

修改代码后服务会自动重启。

### 常见问题

#### Q: 提示 "找不到 Python"

确保 Python 已添加到 PATH，或尝试：

```powershell
py -3.12 -m pip install uv
```

#### Q: uv sync 失败

尝试清理缓存后重试：

```powershell
uv cache clean
uv sync --locked
```

#### Q: 端口被占用

修改启动端口：

```powershell
uv run uvicorn HighwayView.web.application:get_app --host 127.0.0.1 --port 8001 --factory
```

## Windows 生产部署（离线部署）

本节介绍如何在 Windows 服务器上离线部署 HighwayView 生产环境（不使用 Docker，无需服务器联网）。

部署流程分三步：**开发机打包 → 服务器安装 → 启动服务**。

### 1. 开发机打包

在开发机（即当前项目目录）运行打包脚本：

```powershell
.\scripts\pack.bat
```

脚本会：

- 复制平台源码（排除 `.venv`、`db.sqlite3`、`.git` 等）
- 复制 `highway_sdk` 源码（项目同级目录的 `..\highway_sdk`）
- 通过 `uv pip freeze` 生成 `requirements.txt`，再用 `pip download` 下载所有依赖 wheel 到 `wheelhouse/` 目录
- 复制部署脚本和 `.env.example` 配置模板
- 压缩为 `dist\HighwayView-deploy.zip`

将生成的 `dist\HighwayView-deploy.zip` 复制到目标服务器。

> **说明**：`highway_sdk` 不在 `pyproject.toml` 的 dependencies 中，是本地依赖，因此打包时必须包含其源码。

### 2. 服务器安装

#### 前置条件

服务器需要安装：

- **Python 3.12+**（勾选 "Add Python to PATH"）
- **uv**：`powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`

#### 安装步骤

将 zip 包解压到任意目录（如 `D:\HighwayView-deploy`），双击运行 `install.bat`：

```
HighwayView-deploy\
├── HighwayView\          # 平台源码
├── highway_sdk\          # SDK 源码
├── wheelhouse\           # 离线 wheel 包（约 115 个）
├── requirements.txt      # 依赖清单
├── .env.example          # 配置模板
├── install.bat           # 安装脚本
└── run.bat               # 启动脚本
```

`install.bat` 会自动检测 `wheelhouse` 目录：

- **有 wheelhouse**（离线模式）：`uv pip install --no-index --find-links=wheelhouse -r requirements.txt`
- **无 wheelhouse**（在线模式）：`uv sync --locked --no-dev`

安装流程：

1. 检查 uv 是否已安装
2. 首次运行时从 `.env.example` 创建 `.env`（请编辑后再运行一次）
3. 安装平台依赖（离线/在线自动选择）
4. `uv pip install highway_sdk` 安装本地 SDK
5. `uv run alembic upgrade head` 初始化数据库

#### 配置 .env

首次运行 `install.bat` 会创建 `.env`，请编辑以下关键项：

```ini
# 监听所有网卡以便外部访问
HIGHWAYVIEW_HOST=0.0.0.0
HIGHWAYVIEW_PORT=8000

# 生产环境必须关闭 reload
HIGHWAYVIEW_RELOAD=False
HIGHWAYVIEW_ENVIRONMENT=prod

# 必须修改为随机字符串（fastapi-users 密钥）
USERS_SECRET=<请改为32位以上的随机字符串>
```

修改保存后再次运行 `install.bat` 完成依赖安装和数据库初始化。

### 3. 启动服务

#### 前台运行（验证用）

```powershell
.\run.bat
```

启动后访问 `http://<服务器IP>:8000` 验证服务正常，`Ctrl+C` 停止。

#### 注册为 Windows 服务（推荐生产用）

使用 [NSSM](https://nssm.cc/) 将服务注册为后台运行、开机自启：

```powershell
# 1. 下载 nssm.exe 并放到 PATH 或当前目录
# 2. 注册服务（路径需为绝对路径）
nssm install HighwayView "C:\path\to\uv.exe" run python -m HighwayView
nssm set HighwayView AppDirectory "D:\HighwayView-deploy\HighwayView"
nssm set HighwayView AppStdout "D:\HighwayView-deploy\HighwayView\logs\service.out"
nssm set HighwayView AppStderr "D:\HighwayView-deploy\HighwayView\logs\service.err"

# 3. 启动服务
nssm start HighwayView

# 常用命令：
# nssm stop HighwayView     # 停止
# nssm restart HighwayView  # 重启
# nssm remove HighwayView confirm  # 卸载服务
```

### 4. 升级部署

后续代码更新后，重新打包并替换服务器上的 `HighwayView` 目录和 `wheelhouse` 目录，然后：

```powershell
cd D:\HighwayView-deploy\HighwayView
uv pip install --no-index --find-links=..\wheelhouse -r ..\requirements.txt
uv pip install ..\highway_sdk
uv run alembic upgrade head
nssm restart HighwayView
```

## UV

本项目使用 uv。它是一个现代化的依赖管理工具。

运行本项目推荐使用以下命令：

```bash
uv sync --locked
uv run -m HighwayView
```

这将在配置的主机上启动服务器。

你可以在 `/api/docs` 找到 Swagger 文档。

关于 uv 的更多信息，请参阅：https://docs.astral.sh/uv/

## Docker

你可以使用以下命令通过 Docker 启动项目：

```bash
docker compose up --build
```

此命令将在 8000 端口上启动 Web 应用，挂载当前目录并启用自动重载。

但每次修改 `uv.lock` 或 `pyproject.toml` 时，都需要重新构建镜像：

```bash
docker compose build
```

## 项目结构

```bash
$ tree "HighwayView"
HighwayView
├── conftest.py  # 所有测试的 Fixtures。
├── db  # 模块包含数据库配置
│   ├── dao  # 数据访问对象。包含与数据库交互的各种类。
│   └── models  # 包包含 ORM 的各种模型。
├── drivers  # 统一设备驱动接口实现。
│   ├── base.py  # DeviceDriver 抽象接口。
│   ├── factory.py  # DriverFactory 驱动工厂。
│   ├── highway_sdk.py  # HighwaySDKDriver VMS厂商驱动。
│   ├── protocol_adapter.py  # 遗留协议适配器。
│   └── registry.py  # DriverRegistry 协议映射。
├── iot  # 核心 IoT 平台组件。
│   ├── device_manager.py  # 设备生命周期管理。
│   ├── task.py  # DeviceTask 每个设备的异步任务。
│   └── pipeline_engine.py  # 数据管道处理。
├── plugins  # 插件管理器实现。
│   ├── manager.py  # PluginManager 动态加载。
│   └── __init__.py
├── __main__.py  # 启动脚本。启动 uvicorn。
├── services  # 各种外部服务的包，如 rabbit、redis 等。
├── settings.py  # 项目的主要配置设置。
├── static  # 静态资源。
├── tests  # 项目测试。
└── web  # 包包含 Web 服务器。处理器、启动配置。
    ├── api  # 包含所有处理器的包。
    │   ├── iot  # IoT 设备管理 API。
    │   ├── plugins  # 插件管理 API。
    │   └── router.py  # 主路由。
    ├── application.py  # FastAPI 应用配置。
    └── lifespan.py  # 包含启动和关闭时要执行的操作。
```

## 性能优化

系统针对大规模设备接入进行了优化，支持 1000+ 设备并发运行：

### 调度优化

- **事件驱动**：推模式设备使用 `asyncio.Event` 替代轮询，空闲时调度次数接近 0
- **批量写入**：`_data_queue` + `_batch_write_loop` 合并多设备数据更新，DB 写入从 200次/秒降至 ~10次/秒
- **状态去重**：`_status_cache` 内存缓存避免重复写库，减少 90%+ 无效写操作

### 数据库优化

- **SQLite WAL 模式**：通过 `configure_sqlite_for_performance()` 启用，支持并发读写
- **性能参数**：`synchronous=NORMAL`, `cache_size=100MB`, `mmap_size=256MB`, `busy_timeout=5s`
- **批量事务**：单次事务更新多设备数据点，减少锁竞争

### 通信模式

- **拉模式（Pull）**：平台主动调用 `get_xxx()` 获取数据，适用于请求-响应设备
- **推模式（Push）**：设备主动推送数据，事件驱动处理
- **混合模式（Mixed）**：双向通信，`_request_lock` + `_listener_paused` 解决 reader 竞争

## 插件系统

HighwayView 支持热插拔插件系统，允许在不重启服务的情况下添加新的设备驱动。

### 插件规范

插件文件（`.py` 或 `.zip`）必须包含：

```python
PLUGIN_METADATA = {
    "name": "vms_custom_driver",
    "version": "1.0.0",
    "protocol_type": "vms_custom",
    "driver_class": "CustomVMSProtocol",
    "module_name": "custom_protocol",
    "author": "Vendor Name",
    "description": "Custom VMS device driver",
    "requires_highway_sdk": True,
    "dependencies": [],
}

class CustomVMSProtocol:
    def on_message_parsed(self, tags):
        """处理设备数据推送"""
        pass

    def set_data_callback(self, callback):
        """设置数据回调"""
        pass

    def set_{point_address}(self, value):
        """写操作方法"""
        pass

def setup():
    """插件加载时执行"""
    pass

def teardown():
    """插件卸载时执行"""
    pass
```

### 插件管理 API

| 端点                         | 方法   | 功能               |
| ---------------------------- | ------ | ------------------ |
| `/api/plugins/`              | GET    | 列出所有已加载插件 |
| `/api/plugins/{name}`        | GET    | 获取插件详情       |
| `/api/plugins/upload`        | POST   | 上传插件文件       |
| `/api/plugins/{name}/reload` | POST   | 重载插件           |
| `/api/plugins/{name}`        | DELETE | 删除插件           |

### 上传插件示例

```bash
curl -X POST http://localhost:8000/api/plugins/upload \
  -F "file=@custom_driver.py"
```

## 配置

本应用通过环境变量进行配置。

你可以在根目录创建 `.env` 文件，并将所有环境变量放在其中。

所有环境变量必须以 "HIGHWAYVIEW\_" 前缀开头。

例如，如果你在 "HighwayView/settings.py" 中看到一个名为 `random_parameter` 的变量，你应该提供 "HIGHWAYVIEW_RANDOM_PARAMETER" 变量来配置其值。这种行为可以通过在 `HighwayView.settings.Settings.Config` 中覆盖 `env_prefix` 属性来更改。

.env 文件示例：

```bash
HIGHWAYVIEW_RELOAD="True"
HIGHWAYVIEW_PORT="8000"
HIGHWAYVIEW_ENVIRONMENT="dev"
```

关于 BaseSettings 类的更多信息，请参阅：https://pydantic-docs.helpmanual.io/usage/settings/

## OpenTelemetry

如果你想使用 OpenTelemetry collector 启动项目，可以在 docker 命令中添加 `-f ./deploy/docker-compose.otlp.yml`。

如下所示：

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.otlp.yml --project-directory . up
```

此命令将在 http://localhost:3000/ 启动包含完整 OpenTelemetry 技术栈的 Grafana。发送请求后，你可以在 explore 标签页的 drilldown 中查看追踪信息。

此 Docker 配置仅供演示使用，不建议用于生产环境。

关于 OpenTelemetry 的更多信息，请参阅：https://opentelemetry.io/

## Pre-commit

在终端中运行以下命令安装 pre-commit：

```bash
pre-commit install
```

pre-commit 对于在发布代码前检查代码非常有用。它使用 .pre-commit-config.yaml 文件进行配置。

默认情况下它会运行：

- mypy（验证类型）；
- ruff（发现潜在的 bug）；

关于 pre-commit 的更多信息，请参阅：https://pre-commit.com/

## 数据库迁移

如果你想迁移数据库，请运行以下命令：

```bash
# 运行到指定 revision_id 的所有迁移。
alembic upgrade "<revision_id>"

# 运行所有待处理的迁移。
alembic upgrade "head"
```

### 回滚迁移

如果你想回滚迁移，请运行：

```bash
# 回滚到指定的 revision_id。
alembic downgrade <revision_id>

# 回滚所有迁移。
alembic downgrade base
```

### 生成迁移

生成迁移请运行：

```bash
# 自动检测变更。
alembic revision --autogenerate

# 生成空文件。
alembic revision
```

## 运行测试

如果你想在 Docker 中运行测试，只需执行：

```bash
docker compose run --build --rm api pytest -vv .
docker compose down
```

在本地机器上运行测试：

1. 你需要启动所有辅助服务。

我们可以使用 `docker-compose.yaml` 配置来完成。它已经包含了我们需要的一切。

```bash
docker compose up -d --wait db redis rmq kafka nats
```

2. 运行测试。

```bash
pytest -vv .
```
