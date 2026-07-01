"""WebSocket API views for real-time device data."""

import asyncio
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from loguru import logger

router = APIRouter()


class DeviceConnectionManager:
    """Manage WebSocket connections for device data streaming."""

    def __init__(self):
        # device_id -> set of websocket connections
        self.connections: dict[str, set[WebSocket]] = {}
        self.lock = asyncio.Lock()

    async def connect(self, device_id: str, websocket: WebSocket):
        """Accept a new WebSocket connection for a device."""
        await websocket.accept()
        async with self.lock:
            if device_id not in self.connections:
                self.connections[device_id] = set()
            self.connections[device_id].add(websocket)
        logger.info(
            f"WebSocket connected for device {device_id}, total: {len(self.connections[device_id])}"
        )

    async def disconnect(self, device_id: str, websocket: WebSocket):
        """Remove a WebSocket connection."""
        async with self.lock:
            if device_id in self.connections:
                self.connections[device_id].discard(websocket)
                if not self.connections[device_id]:
                    del self.connections[device_id]
        logger.info(f"WebSocket disconnected for device {device_id}")

    async def broadcast_data(self, device_id: str, data: dict[str, Any]):
        """Send data to all WebSocket connections for a device."""
        async with self.lock:
            connections = self.connections.get(device_id, set()).copy()

        if not connections:
            return

        message = json.dumps(
            {
                "type": "data",
                "device_id": device_id,
                "data": data,
            }
        )

        disconnected = []
        for websocket in connections:
            try:
                await websocket.send_text(message)
            except Exception as e:
                logger.warning(f"Failed to send to WebSocket: {e}")
                disconnected.append(websocket)

        # Clean up disconnected connections
        if disconnected:
            async with self.lock:
                for ws in disconnected:
                    if device_id in self.connections:
                        self.connections[device_id].discard(ws)

    async def broadcast_status(
        self, device_id: str, driver_running: bool, reachable: bool
    ):
        """Send status update to all WebSocket connections for a device."""
        async with self.lock:
            connections = self.connections.get(device_id, set()).copy()

        if not connections:
            return

        message = json.dumps(
            {
                "type": "status",
                "device_id": device_id,
                "driver_running": driver_running,
                "reachable": reachable,
            }
        )

        disconnected = []
        for websocket in connections:
            try:
                await websocket.send_text(message)
            except Exception as e:
                logger.warning(f"Failed to send status to WebSocket: {e}")
                disconnected.append(websocket)

        # Clean up disconnected connections
        if disconnected:
            async with self.lock:
                for ws in disconnected:
                    if device_id in self.connections:
                        self.connections[device_id].discard(ws)


# Global connection manager
ws_manager = DeviceConnectionManager()


@router.websocket("/ws/devices/{device_id}")
async def device_websocket(websocket: WebSocket, device_id: str, request: Request):
    """WebSocket endpoint for real-time device data streaming."""
    await ws_manager.connect(device_id, websocket)

    # Send initial status
    from HighwayView.iot import DeviceManager

    device_manager: DeviceManager = request.app.state.device_manager
    driver_running = device_id in device_manager.tasks

    # Get reachable status from database
    from HighwayView.db.models.iot import Device
    from HighwayView.db.session import get_session

    async for session in get_session():
        device = await session.get(Device, device_id)
        reachable = device.reachable if device else False
        break

    await websocket.send_text(
        json.dumps(
            {
                "type": "status",
                "device_id": device_id,
                "driver_running": driver_running,
                "reachable": reachable,
            }
        )
    )

    try:
        while True:
            # Keep connection alive, listen for client messages (optional)
            data = await websocket.receive_text()
            # Client can send commands like {"action": "subscribe", "points": ["brightness", "status"]}
            try:
                msg = json.loads(data)
                if msg.get("action") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        await ws_manager.disconnect(device_id, websocket)
    except Exception as e:
        logger.error(f"WebSocket error for device {device_id}: {e}")
        await ws_manager.disconnect(device_id, websocket)
