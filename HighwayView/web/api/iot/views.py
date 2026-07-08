"""IoT platform API views.

Refactored per first-principles review:
- Removed template endpoints (template layer deleted)
- Removed rule endpoints (merged into pipeline)
- Removed manual point creation (auto-discovered now)
- Device create/update uses protocol_type directly
- Logs support filtering by device_id, level, time range
"""

import asyncio
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from HighwayView.db.dependencies import get_db_session
from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    DeviceLog,
    Pipeline,
    PipelineLog,
)
from HighwayView.iot import DeviceManager
from HighwayView.protocols import ProtocolRegistry
from HighwayView.web.api.iot.schemas import (
    DataPointResponse,
    DeviceCreate,
    DeviceLogResponse,
    DeviceResponse,
    DeviceUpdate,
    DeviceWrite,
    InterfaceInfo,
    PipelineCreate,
    PipelineLogResponse,
    PipelineResponse,
)

router = APIRouter()


async def _ping_device(config: dict) -> bool:
    """Ping device to check network reachability."""
    host = config.get("host")
    if not host:
        return False
    try:
        proc = await asyncio.create_subprocess_exec(
            "ping",
            "-n",
            "1",
            "-w",
            "1000",
            host,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.wait(), timeout=2)
        return proc.returncode == 0
    except (asyncio.TimeoutError, Exception):
        return False


async def _enrich_device_response(
    device: Device, device_manager: DeviceManager
) -> dict:
    """Convert device to response dict with runtime driver_running status."""
    data = {
        "id": device.id,
        "name": device.name,
        "protocol_type": device.protocol_type,
        "config": device.config,
        "status": device.status,
        "poll_interval": device.poll_interval,
        "enabled": device.enabled,
        "reachable": device.reachable,
        "driver_running": device.id in device_manager.tasks,
        "last_seen": device.last_seen,
        "created_at": device.created_at,
    }
    return data


# Device control endpoints
@router.post("/devices/{device_id}/start")
async def start_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
):
    """Start data collection for a device."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    device_manager: DeviceManager = request.app.state.device_manager
    await device_manager.start_device(device_id)
    return {"status": "started", "device_id": device_id}


@router.post("/devices/{device_id}/stop")
async def stop_device(
    device_id: str,
    request: Request,
):
    """Stop data collection for a device."""
    device_manager: DeviceManager = request.app.state.device_manager
    await device_manager.stop_device(device_id)
    return {"status": "stopped", "device_id": device_id}


@router.post("/devices/{device_id}/write")
async def write_device(
    device_id: str,
    data: DeviceWrite,
    request: Request,
):
    """Write a value to a device data point."""
    device_manager: DeviceManager = request.app.state.device_manager
    success = await device_manager.write(device_id, data.point_address, data.value)
    if success:
        return {"status": "success", "device_id": device_id}
    raise HTTPException(status_code=400, detail="Write failed")


# Device endpoints
@router.get("/devices")
async def list_devices(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    """List all devices with runtime driver status."""
    result = await session.execute(select(Device))
    devices = list(result.scalars().all())
    device_manager: DeviceManager = request.app.state.device_manager
    return [await _enrich_device_response(d, device_manager) for d in devices]


@router.post("/devices", status_code=status.HTTP_201_CREATED)
async def create_device(
    data: DeviceCreate,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Create a new device. Points are auto-discovered on start."""
    device = Device(**data.model_dump())
    session.add(device)
    await session.commit()
    await session.refresh(device)
    device_manager: DeviceManager = request.app.state.device_manager
    return await _enrich_device_response(device, device_manager)


@router.get("/devices/{device_id}")
async def get_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Get a device by ID."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    device_manager: DeviceManager = request.app.state.device_manager
    return await _enrich_device_response(device, device_manager)


@router.put("/devices/{device_id}")
async def update_device(
    device_id: str,
    data: DeviceUpdate,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Update a device."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(device, key, value)
    await session.commit()
    await session.refresh(device)
    device_manager: DeviceManager = request.app.state.device_manager
    return await _enrich_device_response(device, device_manager)


@router.post("/devices/{device_id}/ping")
async def ping_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Ping device to check network reachability."""
    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    reachable = await _ping_device(device.config)
    device.reachable = reachable
    await session.commit()

    return {"device_id": device_id, "reachable": reachable}


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a device. Stops it first if running."""
    device_manager: DeviceManager = request.app.state.device_manager
    if device_id in device_manager.tasks:
        await device_manager.stop_device(device_id)

    device = await session.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    await session.delete(device)
    await session.commit()


# Data Point endpoints (read-only, auto-discovered)
@router.get("/devices/{device_id}/points", response_model=list[DataPointResponse])
async def list_points(
    device_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> list[DataPoint]:
    """List all data points for a device (auto-discovered on device start)."""
    result = await session.execute(
        select(DataPoint).where(DataPoint.device_id == device_id)
    )
    return list(result.scalars().all())


# Pipeline endpoints
@router.get("/pipelines", response_model=list[PipelineResponse])
async def list_pipelines(
    session: AsyncSession = Depends(get_db_session),
) -> list[Pipeline]:
    """List all pipelines."""
    result = await session.execute(select(Pipeline))
    return list(result.scalars().all())


@router.post(
    "/pipelines", response_model=PipelineResponse, status_code=status.HTTP_201_CREATED
)
async def create_pipeline(
    data: PipelineCreate,
    session: AsyncSession = Depends(get_db_session),
) -> Pipeline:
    """Create a new pipeline."""
    pipeline = Pipeline(**data.model_dump())
    session.add(pipeline)
    await session.commit()
    await session.refresh(pipeline)
    return pipeline


@router.delete("/pipelines/{pipeline_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pipeline(
    pipeline_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete a pipeline."""
    pipeline = await session.get(Pipeline, pipeline_id)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    await session.delete(pipeline)
    await session.commit()


# Log endpoints - support filtering by device, level, time range
@router.get("/logs/device", response_model=list[DeviceLogResponse])
async def list_device_logs(
    device_id: str | None = Query(None, description="Filter by device ID"),
    level: str | None = Query(
        None, description="Filter by log level (info/warning/error)"
    ),
    start_time: datetime | None = Query(None, description="Start time (inclusive)"),
    end_time: datetime | None = Query(None, description="End time (inclusive)"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of logs"),
    session: AsyncSession = Depends(get_db_session),
) -> list[DeviceLog]:
    """List device logs with optional filtering by device, level, and time range."""
    query = select(DeviceLog)
    if device_id:
        query = query.where(DeviceLog.device_id == device_id)
    if level:
        query = query.where(DeviceLog.level == level)
    if start_time:
        query = query.where(DeviceLog.created_at >= start_time)
    if end_time:
        query = query.where(DeviceLog.created_at <= end_time)
    query = query.order_by(DeviceLog.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


@router.get("/logs/pipeline", response_model=list[PipelineLogResponse])
async def list_pipeline_logs(
    pipeline_id: str | None = Query(None, description="Filter by pipeline ID"),
    limit: int = Query(100, ge=1, le=1000, description="Max number of logs"),
    session: AsyncSession = Depends(get_db_session),
) -> list[PipelineLog]:
    """List pipeline logs."""
    query = select(PipelineLog)
    if pipeline_id:
        query = query.where(PipelineLog.pipeline_id == pipeline_id)
    query = query.order_by(PipelineLog.created_at.desc()).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())


# Device interface info
@router.get("/interfaces", response_model=list[InterfaceInfo])
async def list_interfaces() -> list[dict[str, Any]]:
    """List all available device interfaces with metadata.

    Each interface represents a complete device protocol implementation
    that includes transport layer, data parsing, and data point definitions.
    """
    result = []

    # Highway SDK vendor interfaces (complete implementations)
    try:
        from HighwayView.drivers.registry import DriverRegistry

        for protocol_type, vendor in DriverRegistry.list():
            try:
                from highway_sdk.vendors.registry import registry as sdk_registry

                meta = sdk_registry.get(vendor)
                # Discover data points by scanning device class methods
                data_points = []
                device_cls = meta.device_class
                if isinstance(device_cls, str):
                    import importlib

                    module_path, class_name = device_cls.rsplit(".", 1)
                    module = importlib.import_module(module_path)
                    device_cls = getattr(module, class_name)

                for name in dir(device_cls):
                    if name.startswith("get_") and not name.startswith("_"):
                        attr = getattr(device_cls, name)
                        if callable(attr):
                            point_name = name[4:]  # strip "get_"
                            data_points.append(
                                {"name": point_name, "address": point_name}
                            )

                # Config example with sensible defaults
                config_example = {
                    "host": "192.168.1.100",
                    "port": 5000,
                }

                result.append(
                    {
                        "id": protocol_type,
                        "name": meta.display_name,
                        "device_type": meta.device_type,
                        "transport": "tcp",
                        "description": meta.description,
                        "config_schema": config_example,
                        "data_points": data_points,
                        "source": "highway_sdk",
                    }
                )
            except Exception as e:
                from loguru import logger as _logger

                _logger.warning("Failed to load highway_sdk vendor '{}': {}", vendor, e)
    except ImportError:
        pass

    # Legacy protocol interfaces (transport-only, need manual point config)
    for name in ProtocolRegistry.list_protocols():
        if name == "udp":
            transport = "udp"
        else:
            transport = "tcp"  # mqtt, http, websocket, modbus_tcp all over TCP

        result.append(
            {
                "id": name,
                "name": name.upper(),
                "device_type": "generic",
                "transport": transport,
                "description": f"{name.upper()} protocol adapter",
                "config_schema": {},
                "data_points": [],
                "source": "legacy",
            }
        )

    return result
