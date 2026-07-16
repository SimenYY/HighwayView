# HighwayView 架构说明

> 面向接手者：5 分钟读懂系统怎么跑起来、数据怎么流、各子系统怎么协作。

## 1. 系统总览

HighwayView 是高速公路物联网设备监控平台。核心能力：

- **设备接入**：通过 highway-sdk 统一接入多家 CMS 厂商（电明/丰海/三思/诺瓦/显科），也支持 MQTT/Modbus/TCP/UDP 等协议
- **数据采集**：每台设备一个 asyncio.Task，支持拉模式（主动轮询）、推模式（设备上报）、混合模式
- **数据流转**：事件驱动，设备数据到达即转发（MQTT/Kafka/Webhook），无轮询
- **设备发现**：网段扫描 + 厂商自动识别，一键批量导入
- **告警引擎**：阈值规则 + 责任链升级 + 通知分发

## 2. 数据流

```
设备 ──TCP──> HighwaySDKDriver.poll_all_points()
                    │  CmsTags.flatten() → 扁平 dict {brightness, text_0, ...}
                    ▼
           DeviceManager._handle_data(device_id, tags)
                    │
      ┌─────────────┼─────────────┐
      ▼             ▼             ▼
  _data_queue   PipelineEngine  ws_manager
  (批量写库)     .forward()      .broadcast_data()
      │             │             │
      ▼             ▼             ▼
  _write_batch  MQTT/Kafka/    WebSocket 推送
  (upsert)      Webhook        (前端实时刷新)
```

三个下游路径异常隔离：任一路径失败不影响其他两条。

## 3. 子系统

### 3.1 设备驱动 (`drivers/`)

- `DeviceDriver` 抽象基类定义 connect/disconnect/read/write/poll_all_points 接口
- `HighwaySDKDriver` 是主力实现，封装 highway-sdk v6
- **v6 扁平化输出**：`get_*` 返回 `CmsTags`（pydantic），驱动调用 `.flatten()` 得到扁平 `dict[str, int|float|str]`，如 `{"brightness": 80, "text_0": "前方施工", "font_0": "黑体"}`
- **点位自动创建**：`_write_batch` 用 upsert 逻辑，未知 tag 自动建 DataPoint 行（不丢数据）
- 厂商注册：`DriverRegistry` 映射 `protocol_type`（如 `cms_dianming`）→ vendor 名

### 3.2 设备管理 (`iot/device_manager.py`)

- `DeviceManager` 管理所有设备 task 的生命周期（启动/停止/重连）
- **批量写队列**：`_data_queue` + `_batch_write_loop`，合并多设备更新为单事务（~10 writes/sec）
- **状态去重**：`_status_cache`，状态未变不写 DB
- **三状态**：`driver_running`（运行时，tasks dict）、`reachable`（DB，TCP ping）、`ip_reachable`（DB，自动检测）

### 3.3 数据流转 (`iot/pipeline_engine.py`)

- **事件驱动**：`DeviceManager._handle_data` 直接调 `PipelineEngine.forward()`，数据到达即转发
- **action.type**：`mqtt` / `kafka` / `webhook`（注意：不是 `forward_*`，引擎只认裸类型名）
- **MQTT 模板**：`default`（通用 payload）/ `supaiot`（物联智控格式，series/sn 从设备 config 自动获取）
- **点位映射**（两种独立机制，别混淆）：
  - `point_mapping`：显式白名单，仅转发列出的点位并改名
  - `use_point_aliases`：复用 DataPoint.mapping.alias，有别名的改名、无别名的原样透传
  - 两者共存：显式 mapping 优先

### 3.4 设备自动发现 (`iot/scanner.py` + `web/api/iot/discovery.py`)

- **两阶段扫描**：
  1. TCP 端口扫描（`asyncio.open_connection` + Semaphore 50 并发限流）
  2. 对开放端口并行尝试 5 个 CMS 厂商驱动（`create_device` + `get_brightness` 验证）
- **纯异步、无 DB 依赖**：扫描任务存模块级 dict（内存态，进程重启丢失）
- **单任务限制**：同时只允许 1 个扫描任务（防止网络风暴），第二个返回 409
- **API**：
  - `POST /api/iot/devices/scan` — 启动扫描（返回 task_id）
  - `GET /api/iot/devices/scan/{task_id}` — 查询进度和结果
  - `POST /api/iot/devices/scan/{task_id}/import` — 勾选导入

### 3.5 告警引擎 (`iot/alert_engine.py` + `db/models/alerts.py`)

- **后台任务**：`AlertEngine` 在 `lifespan.py` 随应用启停，每 30s 评估一次
- **规则评估**：`AlertRule`（target_type=point/device，op=>=，threshold），命中则创建 `AlertEvent`（按 rule 去重，活跃期间不重复触发）
- **责任链升级**：未确认的 active 告警超 30min 自动升级（escalated_to），指派给 `default_assignee` 或"值班主管"
- **通知分发**：`channels` 配置 `in_app`（记 NotificationLog）/ `webhook`（httpx POST）
- **API**：`/api/iot/alert-rules`（CRUD）、`/api/iot/alerts`（列表）、`/api/iot/alerts/{id}/ack`（确认）
- **模型**：`AlertRule` / `AlertEvent` / `NotificationLog` / `AnalyticsEvent`

## 4. 前端

- 单页应用，无构建工具：`index.html` + `css/main.css` + `js/*.js`
- 静态资源用 `?v=N` 查询参数缓存破坏
- 驱动名中文化：`formatDriverName()` 映射 `cms_dianming`→`可变信息标志-电明`
- 数据点位标签：`TASK_LABELS` 映射 `brightness`→`亮度及控制方式`
- WebSocket：`/ws/devices/{device_id}` 实时推数据，`/ws/notifications` 全局通知

## 5. 关键约束

- Windows 用 `uvicorn`（非 gunicorn）；`HIGHWAYVIEW_RELOAD=False` 防崩溃
- API 路径参数用 `str`（非 UUID）
- DB 路径固定 `PROJECT_DIR/db.sqlite3`；SQLite WAL 模式
- 所有中间件（Redis/RabbitMQ/Kafka/NATS）可选
- Alembic 迁移文件名 version 不可含 `-`
