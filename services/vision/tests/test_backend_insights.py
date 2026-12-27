import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.config import VisionConfig
from app.database.connection import Database
from app.database.repository import SessionRepository
from app.services.insight_service import (
    InsightConfig,
    InsightService,
    parse_insight_response,
)
from app.services.monitoring_service import MonitoringService

SESSION_START = "2026-12-27T08:00:00.000Z"
SESSION_END = "2026-12-27T08:00:20.000Z"

VALID_INSIGHT = {
    "title": "Classroom Activity Pattern Changed",
    "summary": (
        "Detected posture labels were mostly sitting across 4 stored snapshots, "
        "with standing observations increasing in the final interval."
    ),
    "observed_pattern": "Standing counts rose from 0 to 2 in the last snapshot.",
    "recommendation": (
        "The teacher may review the classroom situation and decide whether any "
        "adjustment is needed."
    ),
    "severity": "medium",
    "evidence": [
        "4 snapshots were stored over 20.0 seconds.",
        "Sitting accounted for 6 of 10 person observations (60%).",
        "Standing reached 2 observations in the final snapshot.",
    ],
}


def make_repository(tmp_path):
    return SessionRepository(Database(tmp_path / "insights.db"))


def make_service(repository):
    return MonitoringService(
        repository=repository,
        config=VisionConfig(),
        snapshot_interval_seconds=5.0,
    )


def add_session(
    repository,
    session_id="session-1",
    *,
    started_at=SESSION_START,
    ended_at=SESSION_END,
    snapshots=(),
):
    repository.create_session(
        session_id=session_id,
        started_at=started_at,
        camera_source="0",
        created_at=started_at,
    )
    for index, counts in enumerate(snapshots):
        repository.insert_snapshot(
            {
                "session_id": session_id,
                "timestamp": f"2026-12-27T08:00:{index * 5:02d}.000Z",
                "people_count": sum(counts.values()),
                "sitting_count": counts.get("sitting", 0),
                "standing_count": counts.get("standing", 0),
                "moving_count": counts.get("moving", 0),
                "unknown_count": counts.get("unknown", 0),
            }
        )
    if ended_at is not None:
        repository.end_session(session_id, ended_at=ended_at, status="stopped")


def standard_snapshots():
    return [
        {"sitting": 2, "standing": 0, "moving": 0, "unknown": 0},
        {"sitting": 2, "standing": 1, "moving": 0, "unknown": 1},
        {"sitting": 1, "standing": 1, "moving": 1, "unknown": 0},
        {"sitting": 1, "standing": 2, "moving": 0, "unknown": 0},
    ]


def make_client(tmp_path, repository, *, generator=None, config=None):
    service = make_service(repository)
    insights = InsightService(
        repository=repository,
        config=config or InsightConfig(api_key="test-key", model="hidden-test-model"),
        generator=generator,
    )
    app = create_app(service, insight_service=insights)
    return TestClient(app)


def test_insight_for_unknown_session_returns_404(tmp_path):
    repository = make_repository(tmp_path)
    with make_client(tmp_path, repository) as client:
        get_response = client.get("/api/sessions/missing/insights")
        post_response = client.post("/api/sessions/missing/insights")
    assert get_response.status_code == 404
    assert post_response.status_code == 404


def test_insufficient_data_is_reported_and_generation_is_blocked(tmp_path):
    repository = make_repository(tmp_path)
    add_session(
        repository,
        snapshots=[{"sitting": 1, "standing": 0, "moving": 0, "unknown": 0}],
    )
    prompts = []

    def generator(prompt):
        prompts.append(prompt)
        return json.dumps(VALID_INSIGHT)

    with make_client(tmp_path, repository, generator=generator) as client:
        get_response = client.get("/api/sessions/session-1/insights")
        post_response = client.post("/api/sessions/session-1/insights")

    assert get_response.status_code == 200
    body = get_response.json()
    assert body["can_generate"] is False
    assert body["insight"] is None
    assert body["data_quality"]["sufficient"] is False
    assert body["data_quality"]["level"] == "insufficient"
    assert body["data_quality"]["snapshot_count"] == 1
    assert any("snapshot" in reason for reason in body["data_quality"]["reasons"])

    assert post_response.status_code == 422
    assert "snapshot" in post_response.json()["detail"].lower()
    assert prompts == []
    assert repository.get_insight("session-1") is None


def test_session_without_person_observations_is_insufficient(tmp_path):
    repository = make_repository(tmp_path)
    add_session(
        repository,
        snapshots=[
            {"sitting": 0, "standing": 0, "moving": 0, "unknown": 0},
            {"sitting": 0, "standing": 0, "moving": 0, "unknown": 0},
        ],
    )
    with make_client(tmp_path, repository, generator=lambda prompt: "{}") as client:
        body = client.get("/api/sessions/session-1/insights").json()
        response = client.post("/api/sessions/session-1/insights")
    assert body["can_generate"] is False
    assert body["data_quality"]["level"] == "insufficient"
    assert any("person observation" in reason for reason in body["data_quality"]["reasons"])
    assert response.status_code == 422


def test_generate_insight_grounds_prompt_and_persists_validated_output(tmp_path):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())
    prompts = []

    def generator(prompt):
        prompts.append(prompt)
        return json.dumps(VALID_INSIGHT)

    with make_client(tmp_path, repository, generator=generator) as client:
        response = client.post("/api/sessions/session-1/insights")
        assert response.status_code == 200
        body = response.json()

        stored = client.get("/api/sessions/session-1/insights")
        assert stored.status_code == 200
        stored_body = stored.json()

    assert len(prompts) == 1
    prompt = prompts[0]
    assert '"sitting":6' in prompt
    assert '"standing":4' in prompt
    assert '"total_person_observations":12' in prompt
    assert '"snapshot_count":4' in prompt
    assert "DATA (JSON, aggregate metrics only)" in prompt
    assert "Do not infer attention" in prompt
    for forbidden in ("keypoints", "bbox", "track_id", "image/jpeg"):
        assert forbidden not in prompt

    assert body["can_generate"] is True
    assert body["data_quality"]["sufficient"] is True
    assert body["data_quality"]["level"] == "medium"
    insight = body["insight"]
    assert insight["session_id"] == "session-1"
    assert "model" not in insight
    assert "openrouter" not in json.dumps(body).lower()
    assert "gemini" not in json.dumps(body).lower()
    assert insight["generated_at"].endswith("Z")
    assert insight["title"] == VALID_INSIGHT["title"]
    assert insight["summary"] == VALID_INSIGHT["summary"]
    assert insight["observed_pattern"] == VALID_INSIGHT["observed_pattern"]
    assert insight["recommendation"] == VALID_INSIGHT["recommendation"]
    assert insight["severity"] == "medium"
    assert insight["evidence"] == VALID_INSIGHT["evidence"]

    assert stored_body == body
    row = repository.get_insight("session-1")
    assert row["model"] == "hidden-test-model"
    assert row["content"]["title"] == VALID_INSIGHT["title"]


def test_regenerate_replaces_stored_insight(tmp_path):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())
    responses = [
        json.dumps(VALID_INSIGHT),
        json.dumps({**VALID_INSIGHT, "title": "Updated observation", "severity": "low"}),
    ]

    with make_client(tmp_path, repository, generator=lambda prompt: responses.pop(0)) as client:
        first = client.post("/api/sessions/session-1/insights").json()
        second = client.post("/api/sessions/session-1/insights").json()
        stored = client.get("/api/sessions/session-1/insights").json()

    assert first["insight"]["title"] == VALID_INSIGHT["title"]
    assert second["insight"]["title"] == "Updated observation"
    assert second["insight"]["severity"] == "low"
    assert stored["insight"]["title"] == "Updated observation"


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        json.dumps({**VALID_INSIGHT, "severity": "critical"}),
        json.dumps({k: v for k, v in VALID_INSIGHT.items() if k != "evidence"}),
        json.dumps({**VALID_INSIGHT, "evidence": []}),
        "",
    ],
)
def test_invalid_ai_response_returns_502_and_persists_nothing(tmp_path, raw):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())
    with make_client(tmp_path, repository, generator=lambda prompt: raw) as client:
        response = client.post("/api/sessions/session-1/insights")
        stored = client.get("/api/sessions/session-1/insights").json()
    assert response.status_code == 502
    assert stored["insight"] is None
    assert repository.get_insight("session-1") is None


def test_provider_exception_returns_502(tmp_path):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())

    def failing_generator(prompt):
        raise RuntimeError("network down")

    with make_client(tmp_path, repository, generator=failing_generator) as client:
        response = client.post("/api/sessions/session-1/insights")
    assert response.status_code == 502
    assert "failed" in response.json()["detail"].lower()
    assert repository.get_insight("session-1") is None


def test_missing_api_key_returns_503_without_calling_provider(tmp_path):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())
    insights = InsightService(
        repository=repository, config=InsightConfig(api_key=None), generator=None
    )
    app = create_app(make_service(repository), insight_service=insights)
    with TestClient(app) as client:
        get_response = client.get("/api/sessions/session-1/insights")
        post_response = client.post("/api/sessions/session-1/insights")
    assert get_response.status_code == 200
    assert get_response.json()["can_generate"] is True
    assert post_response.status_code == 503
    detail = post_response.json()["detail"].lower()
    assert "api key" in detail
    assert "openrouter" not in detail
    assert "gemini" not in detail
    assert "model" not in detail


def test_parses_fenced_json_response():
    fenced = "```json\n" + json.dumps(VALID_INSIGHT) + "\n```"
    parsed = parse_insight_response(fenced)
    assert parsed.title == VALID_INSIGHT["title"]
    assert parsed.severity == "medium"


def test_insight_config_reads_environment(monkeypatch):
    for name in (
        "SMART_ATTEND_OPENROUTER_API_KEY",
        "OPENROUTER_API_KEY",
        "SMART_ATTEND_OPENROUTER_MODEL",
        "SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS",
        "SMART_ATTEND_OPENROUTER_BASE_URL",
        "SMART_ATTEND_GEMINI_API_KEY",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    default_config = InsightConfig.from_env()
    assert default_config.api_key is None
    assert default_config.model == "openrouter/free"
    assert default_config.base_url == "https://openrouter.ai/api/v1"

    monkeypatch.setenv("OPENROUTER_API_KEY", "fallback-key")
    monkeypatch.setenv("SMART_ATTEND_OPENROUTER_MODEL", "provider/model:free")
    monkeypatch.setenv("SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("SMART_ATTEND_OPENROUTER_BASE_URL", "https://example.test/api/v1/")
    config = InsightConfig.from_env()
    assert config.api_key == "fallback-key"
    assert config.model == "provider/model:free"
    assert config.timeout_seconds == 12.5
    assert config.base_url == "https://example.test/api/v1"

    monkeypatch.setenv("SMART_ATTEND_OPENROUTER_API_KEY", "primary-key")
    assert InsightConfig.from_env().api_key == "primary-key"

    monkeypatch.setenv("SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS", "0")
    with pytest.raises(ValueError, match="SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS"):
        InsightConfig.from_env()


class FakeHTTPResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_openrouter_call_sends_grounded_prompt_and_hides_model(tmp_path, monkeypatch):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())
    captured = {}

    def fake_urlopen(request, timeout):
        headers = {key.lower(): value for key, value in request.header_items()}
        captured["url"] = request.full_url
        captured["headers"] = headers
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeHTTPResponse(
            {"choices": [{"message": {"content": json.dumps(VALID_INSIGHT)}}]}
        )

    monkeypatch.setattr(
        "app.services.insight_service.urllib.request.urlopen", fake_urlopen
    )
    config = InsightConfig(
        api_key="hidden-key",
        model="openrouter/free",
        timeout_seconds=17.5,
    )
    with make_client(tmp_path, repository, config=config) as client:
        response = client.post("/api/sessions/session-1/insights")
        stored = client.get("/api/sessions/session-1/insights")

    assert response.status_code == 200
    body = response.json()
    assert "model" not in body["insight"]
    assert "openrouter" not in json.dumps(body).lower()
    assert "hidden-key" not in json.dumps(body)
    assert stored.json() == body
    assert repository.get_insight("session-1")["model"] == "openrouter/free"

    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["headers"]["authorization"] == "Bearer hidden-key"
    assert captured["headers"]["content-type"] == "application/json"
    assert captured["headers"]["x-openrouter-app-visibility"] == "hidden"
    assert captured["timeout"] == 17.5
    request_body = captured["body"]
    assert request_body["model"] == "openrouter/free"
    assert request_body["messages"][0]["role"] == "user"
    prompt = request_body["messages"][0]["content"]
    assert "DATA (JSON, aggregate metrics only)" in prompt
    assert "Do not infer attention" in prompt
    for forbidden in ("keypoints", "bbox", "track_id", "image/jpeg"):
        assert forbidden not in prompt


def test_openrouter_http_error_returns_generic_502(tmp_path, monkeypatch):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())

    def failing_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url, 429, "Too Many Requests", {}, None
        )

    monkeypatch.setattr(
        "app.services.insight_service.urllib.request.urlopen", failing_urlopen
    )
    config = InsightConfig(api_key="hidden-key", model="openrouter/free")
    with make_client(tmp_path, repository, config=config) as client:
        response = client.post("/api/sessions/session-1/insights")

    assert response.status_code == 502
    detail = response.json()["detail"].lower()
    assert "ai insight generation failed" in detail
    assert "openrouter" not in detail
    assert "gemini" not in detail
    assert "hidden-key" not in detail
    assert repository.get_insight("session-1") is None


def test_openrouter_invalid_payload_returns_502(tmp_path, monkeypatch):
    repository = make_repository(tmp_path)
    add_session(repository, snapshots=standard_snapshots())

    monkeypatch.setattr(
        "app.services.insight_service.urllib.request.urlopen",
        lambda request, timeout: FakeHTTPResponse({"choices": []}),
    )
    config = InsightConfig(api_key="hidden-key", model="openrouter/free")
    with make_client(tmp_path, repository, config=config) as client:
        response = client.post("/api/sessions/session-1/insights")

    assert response.status_code == 502
    assert repository.get_insight("session-1") is None


def test_quality_levels_are_deterministic(tmp_path):
    repository = make_repository(tmp_path)
    insights = InsightService(repository=repository, config=InsightConfig())
    analytics = {
        "summary": {
            "snapshot_count": 15,
            "total_person_observations": 30,
            "average_people_count": 2.0,
            "duration_seconds": 75.0,
            "activity_totals": {
                "sitting": 20,
                "standing": 8,
                "moving": 2,
                "unknown": 0,
            },
        }
    }
    quality = insights.assess_quality(analytics)
    assert quality.sufficient is True
    assert quality.level == "high"

    noisy = {
        "summary": {
            **analytics["summary"],
            "activity_totals": {
                "sitting": 5,
                "standing": 5,
                "moving": 0,
                "unknown": 20,
            },
        }
    }
    noisy_quality = insights.assess_quality(noisy)
    assert noisy_quality.sufficient is True
    assert noisy_quality.level == "low"
    assert any("unknown" in reason for reason in noisy_quality.reasons)
