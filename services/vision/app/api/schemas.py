"""Pydantic response and request models for the Phase 2 REST API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ActivityName = Literal["sitting", "standing", "moving", "unknown"]
SessionStatus = Literal["active", "stopped", "error"]


class StartSessionRequest(BaseModel):
    camera_source: int | str | None = Field(
        default=None,
        description=(
            "Optional webcam index or video file path. Defaults to SMART_ATTEND_CAMERA_INDEX."
        ),
    )


class MonitoringSession(BaseModel):
    id: str
    started_at: str
    ended_at: str | None
    status: SessionStatus
    camera_source: str
    created_at: str


class CurrentSessionResponse(BaseModel):
    active: bool
    session: MonitoringSession | None


class SessionListResponse(BaseModel):
    sessions: list[MonitoringSession]


class DetectionItem(BaseModel):
    track_id: int
    activity: ActivityName
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: list[float] = Field(min_length=4, max_length=4)


class DetectionUpdatePayload(BaseModel):
    type: Literal["detection_update"]
    timestamp: str
    session_id: str
    people_count: int = Field(ge=0)
    detections: list[DetectionItem]


class ActivityCounts(BaseModel):
    sitting: int = Field(ge=0)
    standing: int = Field(ge=0)
    moving: int = Field(ge=0)
    unknown: int = Field(ge=0)


class ActivityPercentages(BaseModel):
    sitting: float = Field(ge=0.0, le=100.0)
    standing: float = Field(ge=0.0, le=100.0)
    moving: float = Field(ge=0.0, le=100.0)
    unknown: float = Field(ge=0.0, le=100.0)


class AnalyticsSummary(BaseModel):
    snapshot_count: int = Field(ge=0)
    total_person_observations: int = Field(ge=0)
    average_people_count: float = Field(ge=0.0)
    duration_seconds: float = Field(ge=0.0)
    activity_totals: ActivityCounts
    activity_percentages: ActivityPercentages


class TimeSeriesPoint(BaseModel):
    timestamp: str
    people_count: int = Field(ge=0)
    sitting: int = Field(ge=0)
    standing: int = Field(ge=0)
    moving: int = Field(ge=0)
    unknown: int = Field(ge=0)


class SessionAnalyticsResponse(BaseModel):
    session_id: str
    session: MonitoringSession
    summary: AnalyticsSummary
    time_series: list[TimeSeriesPoint]


class HealthResponse(BaseModel):
    status: Literal["ok", "error"]
    service: str
    database: Literal["ok", "error"]
    active_session: bool
    active_session_id: str | None
    timestamp: str
