"""DeviceTask - manages the lifecycle of a single device as an asyncio Task.

Each device runs in its own asyncio Task, which handles:
- Connection management with automatic reconnection
- Polling loop for poll-mode protocols (Modbus, HTTP, etc.)
- Write command queue for async write operations
- Data event callbacks for push-mode protocols (CMS via highway_sdk)

Lifecycle:
    1. start() → create Task, enter main loop
    2. Main loop:
       a. Connect to device
       b. If connected:
          - Start poll loop (poll-mode) or listen for push events (push-mode)
          - Process write commands from queue
       c. If disconnected:
          - Wait and retry (exponential backoff)
    3. stop() → cancel Task, disconnect device
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from loguru import logger

from HighwayView.db.models.iot import DeviceStatus
from HighwayView.drivers.base import DeviceDriver


class WriteCommand:
    """Represents a write command to be sent to a device."""

    def __init__(
        self, point_address: str, value: Any, future: asyncio.Future[Any]
    ) -> None:
        self.point_address = point_address
        self.value = value
        self.future = future


class DeviceTask:
    """Manages a device's lifecycle in an asyncio Task."""

    def __init__(
        self,
        device_id: str,
        driver: DeviceDriver,
        poll_interval: int = 5,
        status_callback: Callable[[str, DeviceStatus], Awaitable[None]] | None = None,
        data_callback: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        self.device_id = device_id
        self.driver = driver
        self.poll_interval = poll_interval
        self.status_callback = status_callback
        self.data_callback = data_callback
        self.write_queue: asyncio.Queue[WriteCommand] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None
        self.running = False
        self._reconnect_delay = 1.0
        self._max_reconnect_delay = 30.0
        self._connected = False
        # Event-driven: signal when data arrives or write queued
        self._data_event = asyncio.Event()

    @property
    def is_running(self) -> bool:
        return self.running and self.task is not None and not self.task.done()

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def start(self) -> None:
        """Start the device task."""
        if self.is_running:
            logger.warning("Device task %s already running", self.device_id)
            return

        self.running = True
        self._reconnect_delay = 1.0
        self.task = asyncio.create_task(self._main_loop())
        logger.info("Started device task %s", self.device_id)

    async def stop(self) -> None:
        """Stop the device task."""
        self.running = False

        if self.task:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
            self.task = None

        await self.driver.disconnect()
        await self._update_status(DeviceStatus.OFFLINE)
        logger.info("Stopped device task %s", self.device_id)

    async def write(self, point_address: str, value: Any) -> bool:
        """Write a value to the device.

        Args:
            point_address: The address of the data point.
            value: The value to write.

        Returns:
            True if write succeeded, False otherwise.
        """
        if not self.running:
            logger.error("Device task %s not running", self.device_id)
            return False

        if not self._connected:
            logger.error("Device %s not connected", self.device_id)
            return False

        future = asyncio.get_event_loop().create_future()
        command = WriteCommand(point_address, value, future)
        await self.write_queue.put(command)

        try:
            return await asyncio.wait_for(future, timeout=10.0)
        except TimeoutError:
            logger.error("Write timeout for %s", self.device_id)
            return False
        except Exception as e:
            logger.error("Write failed for %s: %s", self.device_id, e)
            return False

    async def _main_loop(self) -> None:
        """Main task loop - handles connection and reconnection."""
        while self.running:
            try:
                connected = await self.driver.connect()
                if connected:
                    self._connected = True
                    await self._update_status(DeviceStatus.ONLINE)
                    self._reconnect_delay = 1.0
                    await self._connected_loop()
                else:
                    self._connected = False
                    await self._update_status(DeviceStatus.OFFLINE)
                    await self._wait_before_reconnect()
            except asyncio.CancelledError:
                break
            except Exception as e:
                self._connected = False
                logger.error("Device task %s error: %s", self.device_id, e)
                await self._update_status(DeviceStatus.ERROR)
                await self._wait_before_reconnect()

        self._connected = False
        await self.driver.disconnect()
        await self._update_status(DeviceStatus.OFFLINE)

    async def _connected_loop(self) -> None:
        """Loop while connected - handles polling and write commands."""
        if self.driver.push_mode:
            await self._push_mode_loop()
        else:
            await self._poll_mode_loop()

    async def _push_mode_loop(self) -> None:
        """Handle push-mode device (data comes from device).

        Event-driven: wait for data events instead of polling.
        """
        self.driver.set_data_callback(self._on_data_received)

        while self.running:
            try:
                if not await self.driver.is_connected():
                    break

                # Wait for data event or write queue (max 1s timeout)
                try:
                    await asyncio.wait_for(self._data_event.wait(), timeout=1.0)
                    self._data_event.clear()
                except TimeoutError:
                    pass

                await self._process_write_queue()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Push mode loop error: %s", e)
                await asyncio.sleep(1.0)

    async def _poll_mode_loop(self) -> None:
        """Handle poll-mode device (actively request data)."""
        self.driver.set_data_callback(self._on_data_received)
        last_poll = datetime.now()

        while self.running:
            try:
                if not await self.driver.is_connected():
                    break

                now = datetime.now()
                if (now - last_poll).total_seconds() >= self.poll_interval:
                    await self._poll_data()
                    last_poll = now

                await self._process_write_queue()

                await asyncio.sleep(0.1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Poll mode loop error: %s", e)
                await asyncio.sleep(1.0)

    async def _poll_data(self) -> None:
        """Poll all data points from device."""
        try:
            if hasattr(self.driver, "poll_all_points"):
                results = await self.driver.poll_all_points()
                if results:
                    logger.debug("Polled data for %s: %s", self.device_id, results)
                    # Trigger callback to pass data to DeviceManager
                    self._on_data_received(results)
        except Exception as e:
            logger.error("Poll failed for %s: %s", self.device_id, e)

    async def _process_write_queue(self) -> None:
        """Process pending write commands from the queue."""
        while not self.write_queue.empty():
            try:
                command = self.write_queue.get_nowait()
                success = await self.driver.write(command.point_address, command.value)
                command.future.set_result(success)
            except asyncio.QueueEmpty:
                break
            except Exception as e:
                logger.error("Write command failed: %s", e)
                if not command.future.done():
                    command.future.set_result(False)

    async def _wait_before_reconnect(self) -> None:
        """Wait before attempting reconnection (exponential backoff)."""
        delay = min(self._reconnect_delay, self._max_reconnect_delay)
        logger.info("Reconnecting %s in %.1fs", self.device_id, delay)
        await asyncio.sleep(delay)
        self._reconnect_delay *= 2

    async def _update_status(self, status: DeviceStatus) -> None:
        """Update device status via callback."""
        if self.status_callback:
            try:
                await self.status_callback(self.device_id, status)
            except Exception as e:
                logger.error("Status callback failed: %s", e)

    def _on_data_received(self, data: dict[str, Any]) -> None:
        """Handle data received from device."""
        if self.data_callback:
            try:
                asyncio.create_task(self.data_callback(self.device_id, data))  # type: ignore[arg-type]  # noqa: RUF006
            except Exception as e:
                logger.error("Data callback failed: %s", e)
        # Signal event for push-mode loop
        self._data_event.set()
