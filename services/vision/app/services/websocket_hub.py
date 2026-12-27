"""Non-blocking, latest-only fan-out from the CV worker thread to WebSockets."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

Payload = dict[str, Any]


class WebSocketHub:
    """Broadcasts detection payloads without ever waiting on a client.

    Each subscriber has a queue of size one: if the pipeline produces a frame
    before the previous one was sent, the older unsent payload is replaced.
    This keeps the inference loop at pipeline speed and never blocks on a slow
    or disconnected WebSocket client.
    """

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_lock = threading.Lock()
        self._subscribers: set[asyncio.Queue[Payload]] = set()
        self._latest: Payload | None = None
        self._latest_lock = threading.Lock()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        with self._loop_lock:
            self._loop = loop

    def unbind_loop(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        with self._loop_lock:
            if loop is None or self._loop is loop:
                self._loop = None

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    @property
    def latest(self) -> Payload | None:
        with self._latest_lock:
            return self._latest

    def clear_latest(self) -> None:
        with self._latest_lock:
            self._latest = None

    def subscribe(self) -> asyncio.Queue[Payload]:
        queue: asyncio.Queue[Payload] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Payload]) -> None:
        self._subscribers.discard(queue)

    def publish_threadsafe(self, payload: Payload) -> None:
        with self._latest_lock:
            self._latest = payload
        with self._loop_lock:
            loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._deliver, payload)
        except RuntimeError:
            logger.debug("WebSocket event loop closed before payload delivery")

    def _deliver(self, payload: Payload) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                pass
