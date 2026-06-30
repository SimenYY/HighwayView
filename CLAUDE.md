# HighwayView - AI Developer Guide

## Project Overview

HighwayView is an IoT platform for highway monitoring devices, supporting multiple protocols (VMS vendors via highway-sdk, MQTT, Modbus, HTTP, TCP, UDP, WebSocket).

**Key Features:**

- Unified DeviceDriver interface for all protocols
- Plugin system for hot-pluggable device drivers
- Per-device asyncio.Task management with auto-reconnection
- Three communication modes: pull (request-response), push (event-driven), mixed (bidirectional)
- Batch write queue for 1000+ device scalability (~10 DB writes/sec)
- SQLite WAL mode for concurrent read/write
- Rule engine and data pipeline processing

## Hard Rules

### Architecture

- **Drivers over Protocols**: New device protocols must be implemented as `DeviceDriver` subclasses in `drivers/`, not `protocols/`
- **Async First**: All I/O operations must be async; use async libraries where available
- **Database Path**: `db_file` must be `PROJECT_DIR / "db.sqlite3"` (never temp directory)
- **API Path Parameters**: Always use `str` type, never `UUID` type

### Safety

- **Template Deletion**: Must check for associated devices before deleting (return 409 Conflict)
- **Device Queries**: Always use `selectinload(Device.template)` to avoid async lazy loading errors
- **No Bare SQL**: Use SQLAlchemy ORM, never raw SQL strings

### Operations

- **Windows Startup**: Use `uvicorn` directly, not `gunicorn`
- **Middleware**: All middleware (Redis, RabbitMQ, Kafka, NATS) must be optional
- **Alembic**: Migration filenames must not contain `-` in version numbers

## Quick Reference

### API Routes

| Route Prefix       | Module                | Description                               |
| ------------------ | --------------------- | ----------------------------------------- |
| `/api/iot/`        | `web/api/iot/`        | Device management, templates, data points |
| `/api/plugins/`    | `web/api/plugins/`    | Plugin upload, list, reload, delete       |
| `/api/echo/`       | `web/api/echo/`       | Echo test endpoints                       |
| `/api/dummy/`      | `web/api/dummy/`      | Dummy CRUD endpoints                      |
| `/api/monitoring/` | `web/api/monitoring/` | Health checks, metrics                    |

### Environment Variables

| Variable                  | Default     | Description        |
| ------------------------- | ----------- | ------------------ |
| `HIGHWAYVIEW_HOST`        | `127.0.0.1` | Server host        |
| `HIGHWAYVIEW_PORT`        | `8000`      | Server port        |
| `HIGHWAYVIEW_RELOAD`      | `false`     | Enable auto-reload |
| `HIGHWAYVIEW_ENVIRONMENT` | `dev`       | Environment mode   |
| `HIGHWAYVIEW_PLUGIN_DIR`  | `./plugins` | Plugin directory   |

### Key Directories

| Directory                | Purpose                                                  |
| ------------------------ | -------------------------------------------------------- |
| `HighwayView/drivers/`   | Device drivers implementing DeviceDriver interface       |
| `HighwayView/iot/`       | Core IoT components (DeviceManager, DeviceTask, engines) |
| `HighwayView/plugins/`   | Plugin manager implementation                            |
| `HighwayView/protocols/` | Legacy protocol adapters (keep for backward compat)      |
| `plugins/`               | Plugin files uploaded at runtime                         |

## Deep Docs

- [README_zh.md](README_zh.md) — Full setup guide (Chinese)
- [README.md](README.md) — Full setup guide (English)
- [.trae/rules/项目规范.md](.trae/rules/项目规范.md) — Project conventions

## Gotchas

- `natsrpy` requires Rust; use `nats-py` instead
- `gunicorn` not supported on Windows; use `uvicorn`
- `psutil` required for taskiq OpenTelemetry middleware
- Redis version conflicts between highway-sdk and platform
- Complex TCP frame structures cannot be reliably configured through UI
