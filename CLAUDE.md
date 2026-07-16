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
- Device auto-discovery (CIDR port scan + 5-vendor parallel probe)
- Alert engine (threshold rules + responsibility-chain escalation + notification dispatch)

## Hard Rules

### Architecture

- **Drivers over Protocols**: New device protocols must be implemented as `DeviceDriver` subclasses in `drivers/`, not `protocols/`
- **Async First**: All I/O operations must be async; use async libraries where available
- **Database Path**: `db_file` must be `PROJECT_DIR / "db.sqlite3"` (never temp directory)
- **API Path Parameters**: Always use `str` type, never `UUID` type
- **Device Model**: Device stores `protocol_type` directly (no template layer); creation is 1-step (select interface + ip + port)
- **Collection Tasks**: `config.tasks` is a string list selecting which `get_*` methods to poll. If set, both `DeviceManager._auto_discover_points` and `HighwaySDKDriver.poll_all_points` filter by it. If empty/missing, all `get_*` methods are used. Edit panel must pre-check based on existing `config.tasks`.
- **CMS Naming**: All 情报板/可变信息标志 protocol types use `cms_*` prefix (e.g., `cms_dianming`). `vms_*` is legacy and migrated to `cms_*` via Alembic.
- **Pipeline**: `action.type` = `mqtt` / `kafka` / `webhook` (NOT `forward_*` — engine only recognizes bare type names); no eval expressions
- **Pipeline Point Mapping**: Two independent mechanisms — do NOT conflate:
    - `point_mapping` = explicit whitelist `{local_name: out_name}`: only listed points forwarded, renamed
    - `use_point_aliases=true` = reuse each `DataPoint.mapping.alias`; points WITH alias renamed, points WITHOUT alias pass through unchanged
    - Both set → explicit `point_mapping` wins (rename merge, explicit overrides). Alias built per **real source `device_id`** (an "all-devices" pipeline still applies aliases)
- **Alert Engine**: `AlertEngine` wired in `lifespan.py` (start/stop with app). Evaluates enabled `AlertRule`s every 30s against latest DB state; fires deduplicated `AlertEvent`; escalates un-acked alerts after 30min via responsibility chain. Webhook channel uses httpx (lazy import).
- **Device Scanner**: `scanner.py` is pure-async, DB-independent; scan tasks stored in module-level dict (in-memory, lost on restart). Only 1 concurrent scan allowed (returns 409). Two phases: TCP port scan (Semaphore 50) → 5-vendor parallel probe via `get_brightness`.

### Safety

- **Device Queries**: Always use `selectinload(Device.points)` to preload points
- **Data Points**: highway-sdk v6 `get_*` returns `CmsTags`; driver calls `.flatten()` → flat `dict[str, int|float|str]` (e.g. `brightness`, `text_0`, `font_0`). `_auto_discover_points` is a no-op for CMS (only logs available tasks); points auto-created by `_write_batch` upsert on first poll. Each point has a `mapping` JSON field `{alias, topic, unit}` for flow rename/routing, edited via `PATCH /api/iot/data-points/{id}`
- **Logs**: `DeviceLog` has `level` field (info/warning/error); API supports `device_id`+`level`+`start_time`+`end_time` filtering
- **No Bare SQL**: Use SQLAlchemy ORM, never raw SQL strings
- **Device Status**: Three statuses - `driver_running` (runtime, from DeviceManager.tasks), `reachable` (DB field, TCP ping), `ip_reachable` (DB field, auto reachability check)

### Operations

- **Windows Startup**: Use `uvicorn` directly, not `gunicorn`
- **Middleware**: All middleware (Redis, RabbitMQ, Kafka, NATS) must be optional
- **Alembic**: Migration filenames must not contain `-` in version numbers

### Frontend

- **XSS Prevention**: Always wrap user data with `esc()` before rendering into HTML
- **Safe Numbers**: Use `fmtValue(val, digits)` — never `.toFixed()` directly on raw values
- **Loading States**: `showSkeleton(elementId, rows)` for skeleton placeholders during data fetch
- **API Clients**: `api(path)` for IoT endpoints (single base path; plugin system removed)
- **Cache Busting**: Static assets versioned via `?v=N` query param; bump on any CSS/JS change
- **Accessibility**: All `<button>` must have `type="button"`; interactive elements need `role`/`aria-label`; SVGs inside controls need `aria-hidden="true"`
- **Grandma-Friendly UI**: Driver names must be Chinese (`formatDriverName` in devices.js maps `cms_dianming`→`可变信息标志-电明`); data point labels via `TASK_LABELS` in `views.py` (`brightness`→`亮度及控制方式`). Never show raw English identifiers to end users.
- **Ping**: `POST /devices/{id}/ping` uses `asyncio.open_connection(host, port)` TCP check (NOT subprocess ICMP — fails on Windows). Updates `device.reachable` field.

## Quick Reference

### API Routes

| Route Prefix       | Module                | Description                                                                 |
| ------------------ | --------------------- | --------------------------------------------------------------------------- |
| `/api/iot/`        | `web/api/iot/`        | Devices, data points, pipelines, logs, interfaces, alerts, device discovery |
| `/api/echo/`       | `web/api/echo/`       | Echo test endpoints                                                         |
| `/api/dummy/`      | `web/api/dummy/`      | Dummy CRUD endpoints                                                        |
| `/api/monitoring/` | `web/api/monitoring/` | Health checks, metrics                                                      |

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

| Directory                | Purpose                                                                   |
| ------------------------ | ------------------------------------------------------------------------- |
| `HighwayView/drivers/`   | Device drivers implementing DeviceDriver interface                        |
| `HighwayView/iot/`       | Core IoT: DeviceManager, DeviceTask, PipelineEngine, AlertEngine, scanner |
| `HighwayView/protocols/` | Legacy protocol adapters (keep for backward compat)                       |
| `HighwayView/static/`    | Frontend SPA: index.html + css/ + js/ (no bundler)                        |
| `scripts/`               | Deployment scripts (pack.bat, install.bat, run.bat)                       |
| `deliverables/`          | Product strategy: PRD, roadmap docs                                       |

## Deep Docs

- [docs/architecture.md](docs/architecture.md) — System architecture & data flow (for newcomers)
- [README_zh.md](README_zh.md) — Full setup guide (Chinese)
- [README.md](README.md) — Full setup guide (English)

## Gotchas

- `natsrpy` requires Rust; use `nats-py` instead
- `gunicorn` not supported on Windows; use `uvicorn`
- `psutil` required for taskiq OpenTelemetry middleware
- Redis version conflicts between highway-sdk and platform
- Complex TCP frame structures cannot be reliably configured through UI
- `HIGHWAYVIEW_RELOAD=True` triggers WatchFiles reload on any file change; on Windows can crash (STATUS_DLL_NOT_FOUND); set to `false` for stable operation
- highway-sdk v6: connect via `connect_device(vendor, host, port, ...)` from `highway_sdk.vendors`; `get_*` return `CmsTags` (pydantic) — call `.flatten()` via driver's `_flatten_result()` to get flat `dict[str, int|float|str]` (e.g. `brightness`, `text_0`, `font_0`, `timestamp`); no `_normalize_sdk_value()` anymore; `BaseTags` deprecated; v6 has **no** `push_mode`/`subscribe`/`listen`/`parse_push_data` (legacy push code is dead — graceful no-op)

## Versioning

- Single source of truth: `version` field in `pyproject.toml`
- Runtime version: `from HighwayView import __version__` (reads from package metadata, falls back to `"dev"`)
- Release flow: bump version in `pyproject.toml` → `git tag vX.Y.Z` → `git push origin vX.Y.Z` → `.\scripts\pack.bat`
