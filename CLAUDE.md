# HighwayView - AI Developer Guide

## Project Overview

HighwayView is an IoT platform for highway monitoring devices, supporting multiple protocols (CMS vendors via highway-sdk, MQTT, Modbus, HTTP, TCP, UDP, WebSocket).

**Key Features:**

- Unified DeviceDriver interface for all protocols
- Per-device asyncio.Task management with auto-reconnection
- Three communication modes: pull (request-response), push (event-driven), mixed (bidirectional)
- Batch write queue for 1000+ device scalability (~10 DB writes/sec)
- SQLite WAL mode for concurrent read/write
- Data pipeline (MQTT/Kafka/Webhook forwarding; no eval expressions)

## Hard Rules

### Architecture

- **Drivers over Protocols**: New device protocols must be implemented as `DeviceDriver` subclasses in `drivers/`, not `protocols/`
- **Async First**: All I/O operations must be async; use async libraries where available
- **Database Path**: `db_file` must be `PROJECT_DIR / "db.sqlite3"` (never temp directory)
- **API Path Parameters**: Always use `str` type, never `UUID` type
- **Device Model**: Device stores `protocol_type` directly (no template layer); creation is 1-step (select interface + ip + port)
- **Collection Tasks**: `config.tasks` is a string list selecting which `get_*` methods to poll. If set, both `DeviceManager._auto_discover_points` and `HighwaySDKDriver.poll_all_points` filter by it. If empty/missing, all `get_*` methods are used. Edit panel must pre-check based on existing `config.tasks`.
- **CMS Naming**: All 情报板/可变信息标志 protocol types use `cms_*` prefix (e.g., `cms_dianming`). `vms_*` is legacy and migrated to `cms_*` via Alembic.
- **Pipeline**: `forward_mqtt` / `forward_kafka` / `forward_webhook` actions (broker+port+topic / HTTP callback); no eval expressions
- **Pipeline Point Mapping**: Two independent mechanisms — do NOT conflate:
  - `point_mapping` = explicit whitelist `{local_name: out_name}`: only listed points forwarded, renamed
  - `use_point_aliases=true` = reuse each `DataPoint.mapping.alias`; points WITH alias renamed, points WITHOUT alias pass through unchanged
  - Both set → explicit `point_mapping` wins (rename merge, explicit overrides). Alias built per **real source `device_id`** (an "all-devices" pipeline still applies aliases)

### Safety

- **Device Queries**: Always use `selectinload(Device.points)` to preload points
- **Data Points**: Auto-discovered from device interface on start (`get_*` method name sans `get_` = point name); `_write_batch` uses upsert (auto-creates unknown tags, never silently drop data). Each point has a `mapping` JSON field `{alias, topic, unit}` for flow rename/routing, edited via `PATCH /api/iot/data-points/{id}`
- **Logs**: `DeviceLog` has `level` field (info/warning/error); API supports `device_id`+`level`+`start_time`+`end_time` filtering
- **No Bare SQL**: Use SQLAlchemy ORM, never raw SQL strings
- **Device Status**: Two independent statuses - `driver_running` (runtime, from DeviceManager.tasks) and `reachable` (DB field, updated by ping endpoint)

### Operations

- **Windows Startup**: Use `uvicorn` directly, not `gunicorn`
- **Middleware**: All middleware (Redis, RabbitMQ, Kafka, NATS) must be optional
- **Alembic**: Migration filenames must not contain `-` in version numbers

### Frontend

- **XSS Prevention**: Always wrap user data with `esc()` before rendering into HTML
- **Safe Numbers**: Use `fmtValue(val, digits)` — never `.toFixed()` directly on raw values
- **Loading States**: `showSkeleton(elementId, rows)` for skeleton placeholders during data fetch
- **API Clients**: `api(path)` for IoT endpoints; `pluginApi(path)` for plugin endpoints (different base paths)
- **Cache Busting**: Static assets versioned via `?v=N` query param; bump on any CSS/JS change
- **Accessibility**: All `<button>` must have `type="button"`; interactive elements need `role`/`aria-label`; SVGs inside controls need `aria-hidden="true"`
- **Grandma-Friendly UI**: Driver names must be Chinese (`formatDriverName` in devices.js maps `cms_dianming`→`可变信息标志-电明`); data point labels via `TASK_LABELS` in `views.py` (`brightness`→`亮度及控制方式`). Never show raw English identifiers to end users.
- **Ping**: `POST /devices/{id}/ping` uses `asyncio.open_connection(host, port)` TCP check (NOT subprocess ICMP — fails on Windows). Updates `device.reachable` field.

## Quick Reference

### API Routes

| Route Prefix       | Module                | Description                                       |
| ------------------ | --------------------- | ------------------------------------------------- |
| `/api/iot/`        | `web/api/iot/`        | Devices, data points, pipelines, logs, interfaces |
| `/api/echo/`       | `web/api/echo/`       | Echo test endpoints                               |
| `/api/dummy/`      | `web/api/dummy/`      | Dummy CRUD endpoints                              |
| `/api/monitoring/` | `web/api/monitoring/` | Health checks, metrics                            |

### Environment Variables

| Variable                  | Default                  | Description                                        |
| ------------------------- | ------------------------ | -------------------------------------------------- |
| `HIGHWAYVIEW_HOST`        | `127.0.0.1`              | Server host                                        |
| `HIGHWAYVIEW_PORT`        | `8000`                   | Server port                                        |
| `HIGHWAYVIEW_RELOAD`      | `false`                  | Enable auto-reload                                 |
| `HIGHWAYVIEW_ENVIRONMENT` | `dev`                    | Environment mode                                   |
| `HIGHWAYVIEW_DB_FILE`     | `PROJECT_DIR/db.sqlite3` | Database file path                                 |
| `USERS_SECRET`            | `""`                     | fastapi-users JWT secret (prod: set random string) |

### Key Directories

| Directory                | Purpose                                                  |
| ------------------------ | -------------------------------------------------------- |
| `HighwayView/drivers/`   | Device drivers implementing DeviceDriver interface       |
| `HighwayView/iot/`       | Core IoT components (DeviceManager, DeviceTask, engines) |
| `HighwayView/protocols/` | Legacy protocol adapters (keep for backward compat)      |
| `HighwayView/static/`    | Frontend SPA: index.html + css/ + js/ (no bundler)       |
| `scripts/`               | Deployment scripts (pack.bat, install.bat, run.bat)      |

## Deep Docs

- [README_zh.md](README_zh.md) — Full setup guide (Chinese)
- [README.md](README.md) — Full setup guide (English)

## Gotchas

- `natsrpy` requires Rust; use `nats-py` instead
- `gunicorn` not supported on Windows; use `uvicorn`
- `psutil` required for taskiq OpenTelemetry middleware
- Redis version conflicts between highway-sdk and platform
- Complex TCP frame structures cannot be reliably configured through UI
- `HIGHWAYVIEW_RELOAD=True` triggers WatchFiles reload on any file change; on Windows can crash (STATUS_DLL_NOT_FOUND); set to `false` for stable operation
- highway-sdk v5: connect via `connect_device(vendor, host, port, ...)` from `highway_sdk.vendors` (builds Transport + BaseDevice); `get_*` return **nested pydantic objects** (e.g. `CmsPlayItem`) — always pass through `_normalize_sdk_value()` before JSON/WebSocket/DB serialization; `BaseTags` is deprecated/empty; v5 has **no** `push_mode`/`subscribe`/`listen`/`parse_push_data` (legacy push code is dead — graceful no-op)

## Versioning

- Single source of truth: `version` field in `pyproject.toml`
- Runtime version: `from HighwayView import __version__` (reads from package metadata, falls back to `"dev"`)
- Release flow: bump version in `pyproject.toml` → `git tag vX.Y.Z` → `git push origin vX.Y.Z` → `.\scripts\pack.bat`
