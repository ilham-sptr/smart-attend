"""Grounded AI classroom insight generation via an OpenRouter-compatible API (Phase 4).

Deterministic analytics are computed by the analytics engine; the AI provider only
turns already-aggregated metrics into a validated, teacher-facing summary. Raw
video, frames, and individual identity data are never sent to the provider.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Annotated, Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.analytics.aggregator import AnalyticsEngine, utc_now_iso
from app.database.repository import SessionRepository

logger = logging.getLogger(__name__)

DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_MODEL = "openrouter/free"
DEFAULT_OPENROUTER_TIMEOUT_SECONDS = 60.0
DEFAULT_MIN_SNAPSHOTS = 2
DEFAULT_MIN_PERSON_OBSERVATIONS = 1
DEFAULT_MIN_DURATION_SECONDS = 5.0
MAX_PROMPT_TIME_SERIES_POINTS = 120


class InsightError(Exception):
    """Base error for insight generation."""


class SessionNotFoundError(InsightError):
    """The requested monitoring session does not exist."""


class InsightNotConfiguredError(InsightError):
    """No AI provider API key is configured on the backend."""


class InsufficientDataError(InsightError):
    """The session does not have enough stored analytics for an insight."""

    def __init__(self, quality: "DataQualityInfo") -> None:
        reasons = " ".join(quality.reasons)
        super().__init__(reasons or "Not enough session data to generate an insight.")
        self.quality = quality


class InsightProviderError(InsightError):
    """The AI provider failed or returned a response that did not pass validation."""


class DataQualityInfo(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sufficient: bool
    level: Literal["insufficient", "low", "medium", "high"]
    reasons: list[str]
    snapshot_count: int = Field(ge=0)
    total_person_observations: int = Field(ge=0)
    duration_seconds: float = Field(ge=0.0)


class InsightContent(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=800)
    observed_pattern: str = Field(min_length=1, max_length=800)
    recommendation: str = Field(min_length=1, max_length=800)
    severity: Literal["low", "medium", "high"]
    evidence: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(
        min_length=1, max_length=6
    )


class InsightRecord(InsightContent):
    session_id: str
    generated_at: str


class SessionInsightResponse(BaseModel):
    session_id: str
    data_quality: DataQualityInfo
    can_generate: bool
    insight: InsightRecord | None


@dataclass(frozen=True)
class InsightConfig:
    api_key: str | None = None
    model: str = DEFAULT_OPENROUTER_MODEL
    timeout_seconds: float = DEFAULT_OPENROUTER_TIMEOUT_SECONDS
    base_url: str = DEFAULT_OPENROUTER_BASE_URL
    min_snapshots: int = DEFAULT_MIN_SNAPSHOTS
    min_person_observations: int = DEFAULT_MIN_PERSON_OBSERVATIONS
    min_duration_seconds: float = DEFAULT_MIN_DURATION_SECONDS

    @classmethod
    def from_env(cls) -> "InsightConfig":
        api_key = (
            os.environ.get("SMART_ATTEND_OPENROUTER_API_KEY")
            or os.environ.get("OPENROUTER_API_KEY")
            or ""
        ).strip()
        model = (
            os.environ.get("SMART_ATTEND_OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL).strip()
            or DEFAULT_OPENROUTER_MODEL
        )
        base_url = (
            os.environ.get("SMART_ATTEND_OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL).strip()
            or DEFAULT_OPENROUTER_BASE_URL
        ).rstrip("/")
        raw_timeout = os.environ.get(
            "SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS",
            str(DEFAULT_OPENROUTER_TIMEOUT_SECONDS),
        )
        try:
            timeout_seconds = float(raw_timeout)
        except ValueError as exc:
            raise ValueError(
                "SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS must be a number, "
                f"got {raw_timeout!r}"
            ) from exc
        if timeout_seconds <= 0.0:
            raise ValueError("SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS must be positive")
        return cls(
            api_key=api_key or None,
            model=model,
            timeout_seconds=timeout_seconds,
            base_url=base_url,
        )


PROMPT_INSTRUCTIONS = """You write a short classroom observation note for a teacher from deterministic aggregate metrics produced by a webcam pose-activity monitor.

Rules you must follow:
1. You only receive aggregate metrics. You cannot see the classroom or any image/video. Do not claim to have observed anything beyond the DATA.
2. Use only numbers present in DATA. Never invent counts, percentages, timestamps, or events. If DATA is sparse, say so plainly and keep claims modest.
3. Activity labels describe estimated body posture and movement only. Do not infer attention, concentration, emotion, psychological state, intent, or academic risk. Never label or identify an individual student.
4. These are counts of observations per snapshot, not unique people. Do not describe them as unique students.
5. The recommendation must leave the decision to the teacher (for example, suggesting the teacher review the situation). Never prescribe automatic action or judgment about a student.
6. severity must be "low", "medium", or "high" and represents how much the observed visual change may warrant teacher review, not a judgment about students.
7. evidence must be 1 to 6 short statements, each citing actual numbers from DATA.
8. Respond with a single JSON object and nothing else, using exactly these keys:
{
  "title": string,
  "summary": string,
  "observed_pattern": string,
  "recommendation": string,
  "severity": "low" | "medium" | "high",
  "evidence": [string, ...]
}
"""


def parse_insight_response(raw: str) -> InsightContent:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        preview = " ".join(text[:200].split())
        raise InsightProviderError(
            f"AI provider returned a non-JSON response ({exc}); preview={preview!r}"
        ) from exc
    if not isinstance(payload, dict):
        raise InsightProviderError("AI provider response must be a JSON object")
    try:
        return InsightContent.model_validate(payload)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors()[:5]
        )
        raise InsightProviderError(
            f"AI provider response did not match the required insight schema: {details}"
        ) from exc


class InsightService:
    def __init__(
        self,
        *,
        repository: SessionRepository,
        analytics: AnalyticsEngine | None = None,
        config: InsightConfig | None = None,
        generator: Callable[[str], str] | None = None,
    ) -> None:
        self._repository = repository
        self._analytics = analytics or AnalyticsEngine()
        self._config = config or InsightConfig()
        self._generator = generator

    @classmethod
    def from_env(
        cls,
        *,
        repository: SessionRepository,
        analytics: AnalyticsEngine | None = None,
    ) -> "InsightService":
        return cls(repository=repository, analytics=analytics, config=InsightConfig.from_env())

    @property
    def model(self) -> str:
        return self._config.model

    @property
    def configured(self) -> bool:
        return self._generator is not None or bool(self._config.api_key)

    def assess_quality(self, analytics: dict[str, Any]) -> DataQualityInfo:
        summary = analytics["summary"]
        snapshots = int(summary["snapshot_count"])
        observations = int(summary["total_person_observations"])
        duration = float(summary["duration_seconds"])
        average_people = float(summary["average_people_count"])

        blocking: list[str] = []
        if snapshots < self._config.min_snapshots:
            blocking.append(
                f"{snapshots} activity snapshot(s) stored; at least "
                f"{self._config.min_snapshots} are required."
            )
        if observations < self._config.min_person_observations:
            blocking.append(
                f"{observations} person observation(s) recorded; at least "
                f"{self._config.min_person_observations} required."
            )
        if duration < self._config.min_duration_seconds:
            blocking.append(
                f"Session duration is {duration:.1f}s; at least "
                f"{self._config.min_duration_seconds:.0f}s required."
            )
        if blocking:
            return DataQualityInfo(
                sufficient=False,
                level="insufficient",
                reasons=blocking,
                snapshot_count=snapshots,
                total_person_observations=observations,
                duration_seconds=duration,
            )

        unknown_share = (
            float(summary["activity_totals"]["unknown"]) / observations if observations else 0.0
        )
        if snapshots >= 12 and duration >= 60.0 and unknown_share <= 0.25:
            level = "high"
        elif snapshots >= 4 and duration >= 15.0 and unknown_share <= 0.5:
            level = "medium"
        else:
            level = "low"

        reasons = [
            f"{snapshots} snapshot(s) over {duration:.1f}s of monitoring.",
            f"{observations} person observation(s); "
            f"{unknown_share * 100:.0f}% classified unknown.",
            f"Average {average_people:.1f} people detected per snapshot.",
        ]
        if unknown_share > 0.5:
            reasons.append(
                "More than half of observations were unknown; treat labels as limited evidence."
            )
        return DataQualityInfo(
            sufficient=True,
            level=level,
            reasons=reasons,
            snapshot_count=snapshots,
            total_person_observations=observations,
            duration_seconds=duration,
        )

    def build_prompt(self, analytics: dict[str, Any], quality: DataQualityInfo) -> str:
        summary = analytics["summary"]
        session = analytics["session"]
        time_series = analytics["time_series"]
        if len(time_series) > MAX_PROMPT_TIME_SERIES_POINTS:
            time_series = time_series[-MAX_PROMPT_TIME_SERIES_POINTS:]
        data = {
            "session": {
                "started_at": session["started_at"],
                "ended_at": session["ended_at"],
                "duration_seconds": summary["duration_seconds"],
            },
            "snapshot_count": summary["snapshot_count"],
            "total_person_observations": summary["total_person_observations"],
            "average_people_count": summary["average_people_count"],
            "activity_totals": summary["activity_totals"],
            "activity_percentages": summary["activity_percentages"],
            "data_quality": {
                "level": quality.level,
                "reasons": quality.reasons,
            },
            "time_series": time_series,
        }
        return (
            f"{PROMPT_INSTRUCTIONS}\n"
            "DATA (JSON, aggregate metrics only):\n"
            f"{json.dumps(data, ensure_ascii=True, separators=(',', ':'))}\n"
        )

    @staticmethod
    def _extract_message_text(payload: dict[str, Any]) -> str:
        error = payload.get("error")
        if error:
            if isinstance(error, dict):
                detail = error.get("message") or error.get("code") or error
                detail_text = " ".join(str(detail)[:300].split())
            else:
                detail_text = " ".join(str(error)[:300].split())
            raise InsightProviderError(
                f"AI provider returned an error response: {detail_text}"
            )
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise InsightProviderError("AI provider returned no choices")
        first = choices[0]
        if not isinstance(first, dict):
            raise InsightProviderError("AI provider returned an invalid choice")
        message = first.get("message")
        if not isinstance(message, dict):
            raise InsightProviderError("AI provider returned no message")
        content = message.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            parts: list[str] = []
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
                elif isinstance(part, str):
                    parts.append(part)
            text = "".join(parts)
        else:
            text = ""
        if not text.strip():
            finish_reason = first.get("finish_reason")
            raise InsightProviderError(
                f"AI provider returned an empty response (finish_reason={finish_reason!r})"
            )
        return text

    def _call_openrouter(self, prompt: str) -> str:
        api_key = self._config.api_key
        if not api_key:
            raise InsightNotConfiguredError("AI provider API key is not configured")
        request_body = json.dumps(
            {
                "model": self._config.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "max_tokens": 4096,
                "reasoning": {"effort": "minimal"},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self._config.base_url}/chat/completions",
            data=request_body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-OpenRouter-App-Visibility": "hidden",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._config.timeout_seconds) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = " ".join(
                    exc.read().decode("utf-8", errors="replace")[:500].split()
                )
            except OSError:
                detail = ""
            suffix = f": {detail}" if detail else ""
            raise InsightProviderError(
                f"AI provider returned HTTP {exc.code}{suffix}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise InsightProviderError("AI provider request failed") from exc
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InsightProviderError("AI provider returned a non-JSON response") from exc
        if not isinstance(payload, dict):
            raise InsightProviderError("AI provider returned an invalid response")
        return self._extract_message_text(payload)

    def _generate_raw(self, prompt: str) -> str:
        if self._generator is not None:
            return self._generator(prompt)
        return self._call_openrouter(prompt)

    def _load(self, session_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        session = self._repository.get_session(session_id)
        if session is None:
            raise SessionNotFoundError("Monitoring session not found.")
        snapshots = self._repository.get_snapshots(session_id)
        analytics = self._analytics.analyze(session, snapshots, now=utc_now_iso())
        return session, analytics

    def _record_to_model(self, session_id: str, row: dict[str, Any]) -> InsightRecord:
        return InsightRecord(
            session_id=session_id,
            generated_at=row["created_at"],
            **row["content"],
        )

    def get_insight(self, session_id: str) -> SessionInsightResponse:
        _, analytics = self._load(session_id)
        quality = self.assess_quality(analytics)
        row = self._repository.get_insight(session_id)
        insight = self._record_to_model(session_id, row) if row is not None else None
        return SessionInsightResponse(
            session_id=session_id,
            data_quality=quality,
            can_generate=quality.sufficient,
            insight=insight,
        )

    def generate_insight(self, session_id: str) -> SessionInsightResponse:
        _, analytics = self._load(session_id)
        quality = self.assess_quality(analytics)
        if not quality.sufficient:
            raise InsufficientDataError(quality)
        if not self.configured:
            raise InsightNotConfiguredError(
                "AI provider API key is not configured on the backend."
            )

        prompt = self.build_prompt(analytics, quality)
        try:
            raw = self._generate_raw(prompt)
        except InsightProviderError:
            raise
        except Exception as exc:
            logger.exception("AI insight provider request failed")
            raise InsightProviderError("AI provider request failed") from exc

        content = parse_insight_response(raw)
        generated_at = utc_now_iso()
        row = self._repository.upsert_insight(
            session_id=session_id,
            created_at=generated_at,
            model=self._config.model,
            content=content.model_dump(),
        )
        return SessionInsightResponse(
            session_id=session_id,
            data_quality=quality,
            can_generate=True,
            insight=self._record_to_model(session_id, row),
        )
