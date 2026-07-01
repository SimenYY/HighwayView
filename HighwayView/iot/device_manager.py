"""DeviceManager for the IoT platform.

Manages device lifecycle: connect → receive data → disconnect.
Uses unified DeviceDriver interface and DeviceTask for per-device management.

Refactored per first-principles review:
- Auto-discovers data points from device interface on start (no manual creation)
- _write_batch uses upsert logic (auto-creates unknown tags, no silent data loss)
- Logs include level field (info/warning/error)
- Device loaded without template (protocol_type stored directly on device)

Data Flow:
    Read Path:
        Push mode: Device → Driver.callback → DeviceTask → DeviceManager._handle_data → DB
        Poll mode: DeviceTask._poll_loop → Driver.read → DeviceTask → DeviceManager._handle_data → DB
    Write Path:
        API → DeviceManager.write → DeviceTask.write_queue → Driver.write → Device
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from HighwayView.db.models.iot import (
    DataPoint,
    Device,
    DeviceLog,
    DeviceStatus,
)
from HighwayView.drivers.factory import DriverFactory
from HighwayView.iot.task import DeviceTask


class DeviceManager:
    """Manages device connections and data collection."""

    def __init__(self, session_factory):
        self.session_factory = session_factory
        self.tasks: dict[str, DeviceTask] = {}
        self.running = False

        # Performance optimization: batch write queue
        self._data_queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self._batch_task: asyncio.Task | None = None
        self._batch_interval = 0.1  # 100ms batch window

        # Status cache to avoid redundant DB writes
        self._status_cache: dict[str, DeviceStatus] = {}

    async def start(self):
        """Start the device manager."""
        self.running = True
        self._batch_task = asyncio.create_task(self._batch_write_loop())
        logger.info("Device manager started")

    async def stop(self):
        """Stop the device manager and disconnect all devices."""
        self.running = False
        if self._batch_task:
            self._batch_task.cancel()
            try:
                await self._batch_task
            except asyncio.CancelledError:
                pass
        for device_id, task in list(self.tasks.items()):
            await task.stop()
        self.tasks.clear()
        logger.info("Device manager stopped")

    async def start_device(self, device_id: str):
        """Start data collection for a device.

        1. Load device from DB (with points preloaded).
        2. Auto-discover data points from interface (for highway_sdk devices).
        3. Create DeviceDriver via DriverFactory.
        4. Create DeviceTask and start it.
        """
        if device_id in self.tasks:
            logger.warning("Device %s already running", device_id)
            return

        async with self.session_factory() as session:
            result = await session.execute(
                select(Device)
                .where(Device.id == device_id)
                .options(selectinload(Device.points))
            )
            device = result.scalars().first()
            if not device:
                logger.error(f"Device {device_id} not found")
                return

            if not device.enabled:
                logger.warning(f"Device {device_id} is disabled")
                return

            # Auto-discover data points from interface
            await self._auto_discover_points(session, device)

            driver = DriverFactory.create(device)
            if not driver:
                logger.error(f"No driver available for device {device_id}")
                await self._log_device_event(
                    session, device_id, "error",
                    f"No driver for protocol {device.protocol_type.value}",
                    level="error",
                )
                return

            task = DeviceTask(
                device_id=device_id,
                driver=driver,
                poll_interval=device.poll_interval,
                status_callback=self._on_status_change,
                data_callback=self._handle_data,
            )
            await task.start()

            self.tasks[device_id] = task
            await self._log_device_event(
                session,
                device_id,
                "connect",
                f"Device started (protocol: {device.protocol_type.value})",
                level="info",
            )
            logger.info(f"Started device {device_id}")

    async def _auto_discover_points(self, session: AsyncSession, device: Device):
        """Auto-discover and create data points from device interface.

        For highway_sdk (VMS) devices, scans get_xxx methods to create points.
        Only creates points that don't already exist (idempotent).
        """
        protocol_type = device.protocol_type.value

        # Only auto-discover for highway_sdk vendor protocols
        if not protocol_type.startswith("vms_"):
            return

        try:
            from highway_sdk.vendors.registry import registry as sdk_registry

            vendor = protocol_type[4:]  # Remove "vms_" prefix
            meta = sdk_registry.get(vendor)

            device_cls = meta.device_class
            if isinstance(device_cls, str):
                import importlib

                module_path, class_name = device_cls.rsplit(".", 1)
                module = importlib.import_module(module_path)
                device_cls = getattr(module, class_name)

            # Scan get_xxx methods to discover points
            discovered = []
            for name in dir(device_cls):
                if name.startswith("get_") and not name.startswith("_"):
                    attr = getattr(device_cls, name)
                    if callable(attr):
                        point_name = name[4:]  # strip "get_"
                        discovered.append(point_name)

            if not discovered:
                return

            # Get existing point addresses to avoid duplicates
            existing_addrs = {p.address for p in device.points}

            # Create missing points
            created = 0
            for point_name in discovered:
                if point_name not in existing_addrs:
                    point = DataPoint(
                        device_id=device.id,
                        name=point_name,
                        address=point_name,
                        data_type="float",
                    )
                    session.add(point)
                    device.points.append(point)
                    created += 1

            if created:
                await session.commit()
                logger.info(f"Auto-discovered {created} points for device {device.id}")

        except Exception as e:
            logger.warning(f"Failed to auto-discover points for {device.id}: {e}")

    async def stop_device(self, device_id: str):
        """Stop data collection for a device."""
        if device_id not in self.tasks:
            logger.warning(f"Device {device_id} not running")
            return

        task = self.tasks.pop(device_id)
        await task.stop()

        async with self.session_factory() as session:
            await self._log_device_event(
                session, device_id, "disconnect", "Device stopped", level="info"
            )

        logger.info(f"Stopped device {device_id}")

    async def write(self, device_id: str, point_address: str, value: Any) -> bool:
        """Write a value to a device data point."""
        if device_id not in self.tasks:
            logger.error(f"Device {device_id} not running")
            return False

        task = self.tasks[device_id]
        success = await task.write(point_address, value)

        if success:
            logger.info(f"Wrote {point_address}={value} to device {device_id}")
            async with self.session_factory() as session:
                await self._log_device_event(
                    session,
                    device_id,
                    "write",
                    f"{point_address}={value}",
                    direction="out",
                    level="info",
                )
        else:
            logger.error(f"Failed to write {point_address} to device {device_id}")
            async with self.session_factory() as session:
                await self._log_device_event(
                    session,
                    device_id,
                    "error",
                    f"Write failed: {point_address}={value}",
                    level="error",
                )

        return success

    async def _handle_data(self, device_id: str, tags: dict[str, Any]):
        """Handle data received from a device. Queue for batch processing."""
        logger.debug(f"Device {device_id} received data: {tags}")
        await self._data_queue.put((device_id, tags))

        # Broadcast to WebSocket clients
        try:
            from HighwayView.web.api.ws import ws_manager

            await ws_manager.broadcast_data(device_id, tags)
        except Exception as e:
            logger.warning(f"Failed to broadcast data for device {device_id}: {e}")

    async def _batch_write_loop(self):
        """Batch write loop - process queued data in batches."""
        while self.running:
            try:
                batch: dict[str, dict[str, Any]] = {}
                batch_start = asyncio.get_event_loop().time()

                while (
                    asyncio.get_event_loop().time() - batch_start < self._batch_interval
                ):
                    try:
                        device_id, tags = await asyncio.wait_for(
                            self._data_queue.get(), timeout=0.01
                        )
                        if device_id in batch:
                            batch[device_id].update(tags)
                        else:
                            batch[device_id] = tags.copy()
                    except asyncio.TimeoutError:
                        break

                if batch:
                    await self._write_batch(batch)

                await asyncio.sleep(0.05)  # 50ms cycle

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Batch write error: {e}")
                await asyncio.sleep(0.1)

    async def _write_batch(self, batch: dict[str, dict[str, Any]]):
        """Write a batch of device data to DB (upsert logic).

        Auto-creates DataPoint rows for unknown tags (no silent data loss).
        For push-mode devices, this ensures all reported tags are stored.
        """
        async with self.session_factory() as session:
            device_ids = list(batch.keys())
            result = await session.execute(
                select(DataPoint).where(DataPoint.device_id.in_(device_ids))
            )
            points = result.scalars().all()

            # Group points by (device_id, address) for fast lookup
            points_map: dict[tuple[str, str], DataPoint] = {}
            for point in points:
                points_map[(point.device_id, point.address)] = point

            updated_count = 0
            created_count = 0

            for device_id, tags in batch.items():
                for tag_addr, value in tags.items():
                    if value is None:
                        continue

                    key = (device_id, tag_addr)
                    point = points_map.get(key)

                    if point is None:
                        # Auto-create missing data point (upsert)
                        point = DataPoint(
                            device_id=device_id,
                            name=tag_addr,
                            address=tag_addr,
                            data_type="float",
                        )
                        session.add(point)
                        points_map[key] = point
                        created_count += 1

                    try:
                        point.value = float(value)
                    except (TypeError, ValueError):
                        point.value = None
                    point.raw_value = str(value)
                    point.updated_at = datetime.utcnow()
                    updated_count += 1

            if updated_count or created_count:
                await session.commit()
                logger.debug(
                    f"Batch: updated {updated_count}, created {created_count} points "
                    f"for {len(batch)} devices"
                )

    async def _on_status_change(self, device_id: str, status: DeviceStatus):
        """Handle device status change (with deduplication)."""
        cached_status = self._status_cache.get(device_id)
        if cached_status == status:
            return

        self._status_cache[device_id] = status
        level = "info" if status != DeviceStatus.ERROR else "error"
        logger.log(level.upper(), f"Device {device_id} status -> {status.value}")

        async with self.session_factory() as session:
            await self._update_device_status(session, device_id, status)

        try:
            from HighwayView.web.api.ws import ws_manager

            driver_running = device_id in self.tasks
            reachable = status != DeviceStatus.OFFLINE
            await ws_manager.broadcast_status(device_id, driver_running, reachable)
        except Exception as e:
            logger.warning(f"Failed to broadcast status for device {device_id}: {e}")

    async def _update_device_status(
        self, session: AsyncSession, device_id: str, status: DeviceStatus
    ):
        """Update device status in DB."""
        device = await session.get(Device, device_id)
        if device:
            device.status = status
            device.last_seen = datetime.utcnow()
            await session.commit()

    async def _log_device_event(
        self,
        session: AsyncSession,
        device_id: str,
        event_type: str,
        payload: str,
        direction: str = "in",
        level: str = "info",
    ):
        """Log a device event to DB with severity level."""
        log = DeviceLog(
            device_id=device_id,
            event_type=event_type,
            direction=direction,
            level=level,
            payload=payload,
        )
        session.add(log)
        await session.commit()
