# HighwayView

This project was generated using fastapi_template.

## UV

This project uses uv. It's a modern dependency management
tool.

To run the project use this set of commands:

```bash
uv sync --locked
uv run -m HighwayView
```

This will start the server on the configured host.

You can find swagger documentation at `/api/docs`.

You can read more about uv here: https://docs.astral.sh/ruff/

## Docker

You can start the project with docker using this command:

```bash
docker compose up --build
```

This command exposes the web application on port 8000, mounts current directory and enables autoreload.

But you have to rebuild image every time you modify `uv.lock` or `pyproject.toml` with this command:

```bash
docker compose build
```

## Performance Optimization

The system is optimized for large-scale device access, supporting 1000+ concurrent devices:

### Scheduling Optimization

- **Event-driven**: Push-mode devices use `asyncio.Event` instead of polling, reducing idle scheduling to near zero
- **Batch writes**: `_data_queue` + `_batch_write_loop` merge multi-device data updates, reducing DB writes from 200/sec to ~10/sec
- **Status deduplication**: `_status_cache` in-memory cache avoids redundant DB writes, reducing 90%+ invalid writes

### Database Optimization

- **SQLite WAL mode**: Enabled via `configure_sqlite_for_performance()`, supporting concurrent read/write
- **Performance parameters**: `synchronous=NORMAL`, `cache_size=100MB`, `mmap_size=256MB`, `busy_timeout=5s`
- **Batch transactions**: Single transaction updates multiple device data points, reducing lock contention

### Communication Modes

- **Pull mode**: Platform actively calls `get_xxx()` to retrieve data, suitable for request-response devices
- **Push mode**: Devices actively push data, handled with event-driven scheduling
- **Mixed mode**: Bidirectional communication, `_request_lock` + `_listener_paused` resolve reader contention

## Project structure

```bash
$ tree "HighwayView"
HighwayView
├── conftest.py  # Fixtures for all tests.
├── db  # module contains db configurations
│   ├── dao  # Data Access Objects. Contains different classes to interact with database.
│   ├── models  # Package contains different models for ORMs.
│   └── utils.py  # Database utilities including SQLite performance configuration.
├── drivers  # Unified device driver interface implementations.
│   ├── base.py  # DeviceDriver abstract interface.
│   ├── factory.py  # DriverFactory for creating drivers.
│   ├── highway_sdk.py  # HighwaySDKDriver for CMS vendors (pull/push/mixed modes).
│   ├── protocol_adapter.py  # Adapter for legacy protocols.
│   └── registry.py  # DriverRegistry for protocol mapping.
├── iot  # Core IoT platform components.
│   ├── device_manager.py  # Manages device lifecycle with batch write optimization.
│   ├── task.py  # DeviceTask for per-device async management (event-driven).
│   ├── pipeline_engine.py  # Data pipeline processing.
│   └── rule_engine.py  # Rule-based action triggering.
├── plugins  # Plugin manager implementation.
│   ├── manager.py  # PluginManager for dynamic loading.
│   └── __init__.py
├── __main__.py  # Startup script. Starts uvicorn.
├── services  # Package for different external services such as rabbit or redis etc.
├── settings.py  # Main configuration settings for project.
├── static  # Static content.
├── tests  # Tests for project.
└── web  # Package contains web server. Handlers, startup config.
    ├── api  # Package with all handlers.
    │   ├── iot  # IoT device management API.
    │   ├── plugins  # Plugin management API.
    │   └── router.py  # Main router.
    ├── application.py  # FastAPI application configuration.
    └── lifespan.py  # Contains actions to perform on startup and shutdown.
```

## Configuration

This application can be configured with environment variables.

You can create `.env` file in the root directory and place all
environment variables here.

All environment variables should start with "HIGHWAYVIEW\_" prefix.

For example if you see in your "HighwayView/settings.py" a variable named like
`random_parameter`, you should provide the "HIGHWAYVIEW_RANDOM_PARAMETER"
variable to configure the value. This behaviour can be changed by overriding `env_prefix` property
in `HighwayView.settings.Settings.Config`.

An example of .env file:

```bash
HIGHWAYVIEW_RELOAD="True"
HIGHWAYVIEW_PORT="8000"
HIGHWAYVIEW_ENVIRONMENT="dev"
```

You can read more about BaseSettings class here: https://pydantic-docs.helpmanual.io/usage/settings/

## OpenTelemetry

If you want to start your project with OpenTelemetry collector
you can add `-f ./deploy/docker-compose.otlp.yml` to your docker command.

Like this:

```bash
docker compose -f docker-compose.yml -f deploy/docker-compose.otlp.yml --project-directory . up
```

This command will start grafana with full opentelemetry stack at http://localhost:3000/.
After sending a requests you can see traces at explore tab in drilldown.

This docker configuration is not supposed to be used in production.
It's only for demo purpose.

You can read more about OpenTelemetry here: https://opentelemetry.io/

## Pre-commit

To install pre-commit simply run inside the shell:

```bash
pre-commit install
```

pre-commit is very useful to check your code before publishing it.
It's configured using .pre-commit-config.yaml file.

By default it runs:

- mypy (validates types);
- ruff (spots possible bugs);

You can read more about pre-commit here: https://pre-commit.com/

## Migrations

If you want to migrate your database, you should run following commands:

```bash
# To run all migrations until the migration with revision_id.
alembic upgrade "<revision_id>"

# To perform all pending migrations.
alembic upgrade "head"
```

### Reverting migrations

If you want to revert migrations, you should run:

```bash
# revert all migrations up to: revision_id.
alembic downgrade <revision_id>

# Revert everything.
 alembic downgrade base
```

### Migration generation

To generate migrations you should run:

```bash
# For automatic change detection.
alembic revision --autogenerate

# For empty file generation.
alembic revision
```

## Running tests

If you want to run it in docker, simply run:

```bash
docker compose run --build --rm api pytest -vv .
docker compose down
```

For running tests on your local machine.

1. you need to start all aux services.

We can do so by using our `docker-compose.yaml` configuration. It already has everything we need.

```bash
docker compose up -d --wait db redis rmq kafka nats
```

2. Run tests.

```bash
pytest -vv .
```
