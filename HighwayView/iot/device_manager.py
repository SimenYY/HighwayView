"""DeviceManager for the IoT platform.

Manages device lifecycle: connect → receive data → disconnect.
Uses unified DeviceDriver interface and DeviceTask for per-device management.

Architecture:
    DeviceManager
        ├── DeviceTask (per device, manages asyncio.Task)
        │   └── DeviceDriver (abstract interface)
        │       ├── HighwaySDKDriver (highway_sdk, push mode)
        │       └── ProtocolAdapterDriver (legacy, poll mode)
        └── DriverFactory (creates drivers based on protocol)

Data Flow:
    Read Path:
        Push mode: Device → Protocol.on_message_parsed → Driver.callback → DeviceTask → DeviceManager._handle_data → DB
        Poll mode: DeviceTask._poll_loop → Driver.read → DeviceTask → DeviceManager._handle_data → DB

    Write Path:
        API → DeviceManager.write → DeviceTask.write_queue → DeviceTask._process_queue → Driver.write → Device

Performance Optimization (1000+ devices):
    - Batch write queue: merge multiple device updates into single DB transaction
    - Status deduplication: only write to DB when status actually changes
    - Event-driven push mode: no polling loop, use asyncio.Event for data arrival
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

        1. Load device and template from DB.
        2. Create DeviceDriver via DriverFactory.
        3. Create DeviceTask and start it.
        4. Update device status.
        """
        if device_id in self.tasks:
            logger.warning("Device %s already running", device_id)
            return

        async with self.session_factory() as session:
            result = await session.execute(
                select(Device)
                .where(Device.id == device_id)
                .options(selectinload(Device.template), selectinload(Device.points))
            )
            device = result.scalars().first()
            if not device:
                logger.error(f"Device {device_id} not found")
                return

            if not device.enabled:
                logger.warning(f"Device {device_id} is disabled")
                return

            driver = DriverFactory.create(device, device.template)
            if not driver:
                logger.error(f"No driver available for device {device_id}")
                await self._log_device_event(
                    session, device_id, "error", "No driver available"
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
                f"Device task started (protocol: {device.template.protocol.value})",
            )
            logger.info(f"Started device {device_id}")

    async def stop_device(self, device_id: str):
        """Stop data collection for a device."""
        if device_id not in self.tasks:
            logger.warning(f"Device {device_id} not running")
            return

        task = self.tasks.pop(device_id)
        await task.stop()

        async with self.session_factory() as session:
            await self._log_device_event(
                session, device_id, "disconnect", "Device task stopped"
            )

        logger.info(f"Stopped device {device_id}")

    async def write(self, device_id: str, point_address: str, value: Any) -> bool:
        """Write a value to a device data point.

        Args:
            device_id: The device ID.
            point_address: The data point address.
            value: The value to write.

        Returns:
            True if write succeeded, False otherwise.
        """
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
                )
        else:
            logger.error(f"Failed to write {point_address} to device {device_id}")

        return success

    async def _handle_data(self, device_id: str, tags: dict[str, Any]):
        """Handle data received from a device.

        Queue data for batch processing instead of immediate DB write.

        Args:
            device_id: Device ID.
            tags: Parsed tag data {point_address: value}.
        """
        logger.debug(f"Device {device_id} received data: {tags}")
        await self._data_queue.put((device_id, tags))

    async def _batch_write_loop(self):
        """Batch write loop - process queued data in batches.

        Collects data from multiple devices and writes to DB in a single transaction.
        This reduces DB load from ~200 writes/sec to ~10 writes/sec for 1000 devices.
        """
        while self.running:
            try:
                # Collect batch of data
                batch: dict[str, dict[str, Any]] = {}
                batch_start = asyncio.get_event_loop().time()

                while (
                    asyncio.get_event_loop().time() - batch_start < self._batch_interval
                ):
                    try:
                        device_id, tags = await asyncio.wait_for(
                            self._data_queue.get(), timeout=0.01
                        )
                        # Merge tags for same device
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
        """Write a batch of device data to DB in a single transaction.

        Args:
            batch: {device_id: {point_address: value}}
        """
        async with self.session_factory() as session:
            # Load all data points for devices in batch
            device_ids = list(batch.keys())
            result = await session.execute(
                select(DataPoint).where(DataPoint.device_id.in_(device_ids))
            )
            points = result.scalars().all()

            # Group points by device_id for fast lookup
            points_by_device: dict[str, list[DataPoint]] = defaultdict(list)
            for point in points:
                points_by_device[point.device_id].append(point)

            # Update all points
            updated_count = 0
            for device_id, tags in batch.items():
                device_points = points_by_device.get(device_id, [])
                for point in device_points:
                    tag_field = point.address
                    if tag_field in tags:
                        value = tags[tag_field]
                        if value is not None:
                            try:
                                point.value = float(value)
                            except (TypeError, ValueError):
                                point.value = None
                            point.raw_value = str(value)
                            point.updated_at = datetime.utcnow()
                            updated_count += 1

            if updated_count > 0:
                await session.commit()
                logger.debug(
                    f"Batch updated {updated_count} points for {len(batch)} devices"
                )

    async def _on_status_change(self, device_id: str, status: DeviceStatus):
        """Handle device status change.

        Only write to DB if status actually changed (deduplication).
        """
        # Check cache first
        cached_status = self._status_cache.get(device_id)
        if cached_status == status:
            return  # No change, skip DB write

        # Update cache
        self._status_cache[device_id] = status
        logger.info(f"Device {device_id} status changed to {status.value}")

        # Write to DB
        async with self.session_factory() as session:
            await self._update_device_status(session, device_id, status)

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
    ):
        """Log a device event to DB."""
        log = DeviceLog(
            device_id=device_id,
            event_type=event_type,
            direction=direction,
            payload=payload,
        )
        session.add(log)
        await session.commit()
