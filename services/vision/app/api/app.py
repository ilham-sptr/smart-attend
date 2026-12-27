"""FastAPI application factory for Smart Attend Phase 2."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.services.monitoring_service import MonitoringService
from app.services.websocket_hub import WebSocketHub

from .routes import router as api_router
from .websocket import router as websocket_router


def create_app(service: MonitoringService | None = None) -> FastAPI:
    """Build the app. Tests may inject a service with fake camera/processor."""
    hub = service.hub if service is not None else WebSocketHub()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        active_service = getattr(application.state, "service", None)
        if active_service is None:
            active_service = MonitoringService.from_env(hub=hub)
            application.state.service = active_service
        hub.bind_loop(asyncio.get_running_loop())
        try:
            yield
        finally:
            try:
                application.state.service.shutdown()
            finally:
                hub.unbind_loop()

    application = FastAPI(
        title="Smart Attend Backend",
        version="0.2.0",
        description=(
            "Local FastAPI backend for Smart Attend Phase 2. It exposes the Phase 1 "
            "computer-vision pipeline over REST/WebSocket and stores session analytics "
            "in SQLite. Activity labels describe posture/movement only and are not "
            "attention or learning-quality indicators."
        ),
        lifespan=lifespan,
    )
    if service is not None:
        application.state.service = service
    application.include_router(api_router)
    application.include_router(websocket_router)
    return application


app = create_app()
