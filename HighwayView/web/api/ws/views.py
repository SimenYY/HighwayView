"""WebSocket API views for real-time device data."""

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from loguru import logger

router = APIRouter()


class DeviceConnectionManager:
    """Manage WebSocket connections for device data streaming."""

    def __init__(self) -> None:
        # device_id -> set of websocket connections
        self.connections: dict[str, set[WebSocket]] = {}
        # global connections (notification center — receives all events)
        self.global_connections: set[WebSocket] = set()
        self.lock = asyncio.Lock()

    async def connect(self, device_id: str, websocket: WebSocket) -> None:
        """Accept a new WebSocket connection for a device."""
        await websocket.accept()
        async with self.lock:
            if device_id not in self.connections:
                self.connections[device_id] = set()
            self.connections[device_id].add(websocket)
        logger.info(
            "WebSocket connected for device %s, total: %d",
            device_id,
            len(self.connections[device_id]),
        )

    async def disconnect(self, device_id: str, websocket: WebSocket) -> None:
        """Remove a WebSocket connection."""
        async with self.lock:
            if device_id in self.connections:
                self.connections[device_id].discard(websocket)
                if not self.connections[device_id]:
                    del self.connections[device_id]
        logger.info(f"WebSocket disconnected for device {device_id}")

    async def broadcast_data(self, device_id: str, data: dict[str, Any]) -> None:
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
        self,
        device_id: str,
        driver_running: bool,
        reachable: bool,
        ip_reachable: bool | None = None,
    ) -> None:
        """Send status update to all WebSocket connections for a device."""
        async with self.lock:
            connections = self.connections.get(device_id, set()).copy()

        if not connections:
            return

        payload: dict[str, Any] = {
            "type": "status",
            "device_id": device_id,
            "driver_running": driver_running,
            "reachable": reachable,
        }
        if ip_reachable is not None:
            payload["ip_reachable"] = ip_reachable
        message = json.dumps(payload)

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

    async def broadcast_global(self, message: dict[str, Any]) -> None:
        """Send a message to all global (notification) connections."""
        async with self.lock:
            connections = self.global_connections.copy()

        if not connections:
            return

        msg_str = json.dumps(message)
        disconnected = []
        for ws in connections:
            try:
                await ws.send_text(msg_str)
            except Exception as e:
                logger.warning(f"Failed to send global WS: {e}")
                disconnected.append(ws)

        if disconnected:
            async with self.lock:
                for ws in disconnected:
                    self.global_connections.discard(ws)


# Global connection manager
ws_manager = DeviceConnectionManager()


@router.websocket("/ws/notifications")
async def notifications_websocket(websocket: WebSocket) -> None:
    """Global WebSocket for device status notifications (notification center)."""
    await websocket.accept()
    async with ws_manager.lock:
        ws_manager.global_connections.add(websocket)
    logger.info(f"Global WS connected, total: {len(ws_manager.global_connections)}")
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        async with ws_manager.lock:
            ws_manager.global_connections.discard(websocket)
        logger.info("Global WS disconnected")
    except Exception as e:
        logger.error(f"Global WS error: {e}")
        async with ws_manager.lock:
            ws_manager.global_connections.discard(websocket)


@router.websocket("/ws/devices/{device_id}")
async def device_websocket(
    websocket: WebSocket, device_id: str, request: Request
) -> None:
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
        ip_reachable = device.ip_reachable if device else False
        break

    await websocket.send_text(
        json.dumps(
            {
                "type": "status",
                "device_id": device_id,
                "driver_running": driver_running,
                "reachable": reachable,
                "ip_reachable": ip_reachable,
            }
        )
    )

    try:
        while True:
            # Keep connection alive, listen for client messages (optional)
            data = await websocket.receive_text()
            # Client can send commands like {"action": "subscribe", ...}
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
