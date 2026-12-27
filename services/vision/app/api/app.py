"""FastAPI application factory for Smart Attend Phase 2."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.services.insight_service import InsightService
from app.services.monitoring_service import MonitoringService
from app.services.websocket_hub import WebSocketHub

from .routes import router as api_router
from .websocket import router as websocket_router


def create_app(
    service: MonitoringService | None = None,
    insight_service: InsightService | None = None,
) -> FastAPI:
    """Build the app. Tests may inject a service with fake camera/processor."""
    hub = service.hub if service is not None else WebSocketHub()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        active_service = getattr(application.state, "service", None)
        if active_service is None:
            active_service = MonitoringService.from_env(hub=hub)
            application.state.service = active_service
        if getattr(application.state, "insight_service", None) is None:
            application.state.insight_service = InsightService.from_env(
                repository=active_service.repository
            )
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
        version="0.4.0",
        description=(
            "Local FastAPI backend for Smart Attend Phase 4. It exposes the Phase 1 "
            "computer-vision pipeline over REST/WebSocket, stores session analytics "
            "in SQLite, and generates grounded Gemini insights from aggregate metrics "
            "only. Activity labels describe posture/movement only and are not "
            "attention or learning-quality indicators."
        ),
        lifespan=lifespan,
    )
    if service is not None:
        application.state.service = service
    if insight_service is not None:
        application.state.insight_service = insight_service
    raw_origins = os.environ.get(
        "SMART_ATTEND_CORS_ORIGINS",
        (
            "http://localhost:3000,http://127.0.0.1:3000,"
            "http://localhost:3001,http://127.0.0.1:3001"
        ),
    )
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Preview-Timestamp"],
    )
    application.include_router(api_router)
    application.include_router(websocket_router)
    return application


app = create_app()
