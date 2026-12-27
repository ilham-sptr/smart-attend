"""WebSocket fan-out of actual CV detection updates."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.monitoring_service import MonitoringService

logger = logging.getLogger(__name__)
router = APIRouter()


async def _watch_client_disconnect(websocket: WebSocket) -> None:
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                return
    except (WebSocketDisconnect, RuntimeError):
        return


@router.websocket("/ws/monitoring")
async def monitoring_socket(websocket: WebSocket) -> None:
    """Push latest detection updates; never receives or stores raw video."""
    await websocket.accept()
    service: MonitoringService = websocket.app.state.service
    hub = service.hub
    queue = hub.subscribe()
    watcher = asyncio.create_task(_watch_client_disconnect(websocket))
    try:
        latest = hub.latest
        if latest is not None:
            await websocket.send_json(latest)
        while not watcher.done():
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=0.5)
            except asyncio.TimeoutError:
                continue
            await websocket.send_json(payload)
    except (WebSocketDisconnect, RuntimeError, ConnectionError, asyncio.CancelledError):
        pass
    except Exception:
        logger.exception("WebSocket monitoring handler stopped after send error")
    finally:
        hub.unsubscribe(queue)
        watcher.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await watcher
