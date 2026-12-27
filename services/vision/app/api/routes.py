"""REST endpoints for Smart Attend Phase 2."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from app.analytics.aggregator import utc_now_iso
from app.services.insight_service import (
    InsightNotConfiguredError,
    InsightProviderError,
    InsightService,
    InsufficientDataError,
    SessionInsightResponse,
    SessionNotFoundError,
)
from app.services.monitoring_service import (
    CameraUnavailableError,
    MonitoringError,
    MonitoringService,
    NoActiveSession,
    PipelineUnavailableError,
    SessionAlreadyActive,
)

from .schemas import (
    CurrentSessionResponse,
    HealthResponse,
    MonitoringSession,
    SessionAnalyticsResponse,
    SessionListResponse,
    StartSessionRequest,
)

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/api")


def get_service(request: Request) -> MonitoringService:
    return request.app.state.service


def get_insight_service(request: Request) -> InsightService:
    service = getattr(request.app.state, "insight_service", None)
    if service is None:
        service = InsightService.from_env(repository=request.app.state.service.repository)
        request.app.state.insight_service = service
    return service


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Backend health check",
    responses={503: {"description": "Database unavailable"}},
)
def health(service: MonitoringService = Depends(get_service)):
    timestamp = utc_now_iso()
    try:
        database_ok = service.ping()
    except Exception:
        database_ok = False
        logger.exception("Database health check failed")

    active_session = None
    if database_ok:
        try:
            active_session = service.get_active_session()
        except Exception:
            database_ok = False
            logger.exception("Unable to read active session during health check")

    payload = HealthResponse(
        status="ok" if database_ok else "error",
        service="smart-attend-backend",
        database="ok" if database_ok else "error",
        active_session=active_session is not None,
        active_session_id=active_session["id"] if active_session else None,
        timestamp=timestamp,
    )
    if not database_ok:
        return JSONResponse(status_code=503, content=payload.model_dump())
    return payload


@router.post(
    "/sessions/start",
    response_model=MonitoringSession,
    status_code=201,
    summary="Start the single active monitoring session",
    responses={
        409: {"description": "A monitoring session is already active"},
        503: {"description": "Camera or CV pipeline unavailable"},
    },
)
def start_session(
    payload: StartSessionRequest | None = None,
    service: MonitoringService = Depends(get_service),
) -> MonitoringSession:
    source = payload.camera_source if payload is not None else None
    try:
        session = service.start_session(source)
    except SessionAlreadyActive as exc:
        detail = "A monitoring session is already active"
        if exc.session_id:
            detail += f" (session_id={exc.session_id})"
        raise HTTPException(status_code=409, detail=detail) from exc
    except CameraUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Camera unavailable: {exc}") from exc
    except PipelineUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MonitoringError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return MonitoringSession.model_validate(session)


@router.post(
    "/sessions/stop",
    response_model=MonitoringSession,
    summary="Stop the active monitoring session",
    responses={
        409: {"description": "No active monitoring session"},
        500: {"description": "Monitoring pipeline did not stop in time"},
    },
)
def stop_session(service: MonitoringService = Depends(get_service)) -> MonitoringSession:
    try:
        session = service.stop_session()
    except NoActiveSession as exc:
        raise HTTPException(status_code=409, detail="No active monitoring session.") from exc
    except MonitoringError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return MonitoringSession.model_validate(session)


@router.get(
    "/sessions/current",
    response_model=CurrentSessionResponse,
    summary="Get the currently active session, if any",
)
def current_session(
    service: MonitoringService = Depends(get_service),
) -> CurrentSessionResponse:
    session = service.get_active_session()
    return CurrentSessionResponse(
        active=session is not None,
        session=MonitoringSession.model_validate(session) if session else None,
    )


@router.get(
    "/sessions/current/preview",
    summary="Get the latest camera frame from the active session",
    responses={
        200: {"content": {"image/jpeg": {}}, "description": "Latest JPEG preview frame"},
        404: {"description": "No active session or no camera frame available yet"},
    },
)
def current_preview(service: MonitoringService = Depends(get_service)) -> Response:
    preview = service.get_preview_jpeg()
    if preview is None:
        raise HTTPException(
            status_code=404,
            detail="No camera preview available. Start a monitoring session or wait for the first frame.",
        )
    jpeg, timestamp = preview
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Preview-Timestamp": timestamp,
        },
    )


@router.get(
    "/sessions",
    response_model=SessionListResponse,
    summary="List monitoring sessions, newest first",
)
def list_sessions(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: MonitoringService = Depends(get_service),
) -> SessionListResponse:
    sessions = service.list_sessions(limit=limit, offset=offset)
    return SessionListResponse(
        sessions=[MonitoringSession.model_validate(session) for session in sessions]
    )


@router.get(
    "/sessions/{session_id}/analytics",
    response_model=SessionAnalyticsResponse,
    summary="Get aggregated activity analytics for a session",
    responses={404: {"description": "Session not found"}},
)
def session_analytics(
    session_id: str,
    service: MonitoringService = Depends(get_service),
) -> SessionAnalyticsResponse:
    analytics = service.get_analytics(session_id)
    if analytics is None:
        raise HTTPException(status_code=404, detail="Monitoring session not found.")
    return SessionAnalyticsResponse.model_validate(analytics)


@router.get(
    "/sessions/{session_id}/insights",
    response_model=SessionInsightResponse,
    summary="Get the stored AI insight and data quality for a session",
    responses={404: {"description": "Session not found"}},
)
def get_session_insight(
    session_id: str,
    insights: InsightService = Depends(get_insight_service),
) -> SessionInsightResponse:
    try:
        return insights.get_insight(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/sessions/{session_id}/insights",
    response_model=SessionInsightResponse,
    summary="Generate a grounded AI insight from stored aggregate metrics",
    responses={
        404: {"description": "Session not found"},
        422: {"description": "Not enough session data to generate an insight"},
        502: {"description": "AI request failed or returned an invalid response"},
        503: {"description": "AI provider API key is not configured"},
    },
)
def generate_session_insight(
    session_id: str,
    insights: InsightService = Depends(get_insight_service),
) -> SessionInsightResponse:
    try:
        return insights.generate_insight(session_id)
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InsufficientDataError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except InsightNotConfiguredError as exc:
        detail = str(exc)
        if "API key" in detail:
            detail = (
                f"{detail} Configure the backend AI insight provider key and restart it."
            )
        raise HTTPException(status_code=503, detail=detail) from exc
    except InsightProviderError as exc:
        logger.warning("Insight generation failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="AI insight generation failed. Check backend logs and try again.",
        ) from exc
