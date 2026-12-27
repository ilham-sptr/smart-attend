import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.config import VisionConfig
from app.database.connection import Database
from app.database.repository import SessionRepository
from app.services.monitoring_service import MonitoringService
from app.services.websocket_hub import WebSocketHub


@dataclass
class FakeDetection:
    track_id: int
    activity: str
    activity_confidence: float
    bbox: tuple[float, float, float, float]


def default_detections(frame_number: int, now: float) -> list[FakeDetection]:
    return [
        FakeDetection(1, "sitting", 0.9, (10.0, 10.0, 50.0, 100.0)),
        FakeDetection(1, "standing", 0.8, (10.0, 10.0, 50.0, 100.0)),
        FakeDetection(2, "moving", 0.7, (60.0, 10.0, 100.0, 100.0)),
    ]


class FakeCapture:
    def __init__(self, always_fail: bool = False, video_fps: float = 0.0) -> None:
        self.always_fail = always_fail
        self.video_fps = video_fps
        self.released = False
        self.reads = 0

    def read(self):
        if self.released or self.always_fail:
            return False, None
        self.reads += 1
        return True, np.zeros((8, 8, 3), dtype=np.uint8)

    def release(self) -> None:
        self.released = True

    def get(self, prop: int) -> float:
        if prop == cv2.CAP_PROP_FPS:
            return self.video_fps
        return 0.0


class FakeCameraSource:
    def __init__(self, fail: bool = False, capture_kwargs: dict | None = None) -> None:
        self.fail = fail
        self.capture_kwargs = capture_kwargs or {}
        self.calls = 0
        self.sources: list = []
        self.captures: list[FakeCapture] = []

    def __call__(self, source):
        self.calls += 1
        self.sources.append(source)
        if self.fail:
            raise RuntimeError("simulated webcam unavailable")
        capture = FakeCapture(**self.capture_kwargs)
        self.captures.append(capture)
        return capture


class FakeProcessor:
    def __init__(self, factory: "FakeProcessorFactory") -> None:
        self._factory = factory
        self.calls = 0

    def process(self, frame, now: float):
        if self._factory.delay > 0:
            time.sleep(self._factory.delay)
        self.calls += 1
        return list(self._factory.provider(self.calls, now))


class FakeProcessorFactory:
    def __init__(self, provider=default_detections, delay: float = 0.005) -> None:
        self.provider = provider
        self.delay = delay
        self.instances: list[FakeProcessor] = []

    def __call__(self, config: VisionConfig):
        processor = FakeProcessor(self)
        self.instances.append(processor)
        return processor


@dataclass
class Backend:
    app: object
    service: MonitoringService
    repo: SessionRepository
    database: Database
    hub: WebSocketHub
    camera: FakeCameraSource
    processors: FakeProcessorFactory


def make_backend(
    tmp_path,
    *,
    interval: float = 0.06,
    camera_fail: bool = False,
    capture_kwargs: dict | None = None,
    provider=default_detections,
    delay: float = 0.005,
    db_name: str = "backend.db",
) -> Backend:
    database = Database(tmp_path / db_name)
    repo = SessionRepository(database)
    camera = FakeCameraSource(fail=camera_fail, capture_kwargs=capture_kwargs)
    processors = FakeProcessorFactory(provider=provider, delay=delay)
    hub = WebSocketHub()
    service = MonitoringService(
        repository=repo,
        config=VisionConfig(),
        hub=hub,
        snapshot_interval_seconds=interval,
        camera_opener=camera,
        processor_factory=processors,
    )
    app = create_app(service)
    return Backend(app, service, repo, database, hub, camera, processors)


def wait_until(predicate, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("Condition was not met before timeout")


def test_health_check_returns_ok_and_idle_state(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "smart-attend-backend"
    assert body["database"] == "ok"
    assert body["active_session"] is False
    assert body["active_session_id"] is None
    datetime.fromisoformat(body["timestamp"].replace("Z", "+00:00"))


def test_default_app_factory_reads_database_path_from_environment(tmp_path, monkeypatch):
    database_path = tmp_path / "default-env.db"
    monkeypatch.setenv("SMART_ATTEND_DATABASE_PATH", str(database_path))
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["active_session"] is False
        assert client.get("/api/sessions").json() == {"sessions": []}
    assert database_path.exists()


def test_start_and_stop_session_controls_one_pipeline(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        started = client.post("/api/sessions/start")
        assert started.status_code == 201
        session = started.json()
        session_id = session["id"]
        assert session["status"] == "active"
        assert session["ended_at"] is None
        assert session["camera_source"] == "0"
        assert session["started_at"] == session["created_at"]

        current = client.get("/api/sessions/current")
        assert current.status_code == 200
        assert current.json()["active"] is True
        assert current.json()["session"]["id"] == session_id

        history = client.get("/api/sessions")
        assert history.status_code == 200
        assert [item["id"] for item in history.json()["sessions"]] == [session_id]

        health = client.get("/api/health").json()
        assert health["active_session"] is True
        assert health["active_session_id"] == session_id

        stopped = client.post("/api/sessions/stop")
        assert stopped.status_code == 200
        stopped_session = stopped.json()
        assert stopped_session["id"] == session_id
        assert stopped_session["status"] == "stopped"
        assert stopped_session["ended_at"] is not None
        assert stopped_session["ended_at"] >= stopped_session["started_at"]

        current_after = client.get("/api/sessions/current").json()
        assert current_after == {"active": False, "session": None}

        second_stop = client.post("/api/sessions/stop")
        assert second_stop.status_code == 409

    assert backend.camera.calls == 1
    assert len(backend.camera.captures) == 1
    assert backend.camera.captures[0].released is True
    assert backend.service.get_active_session() is None


def test_cors_allows_local_frontend_origin(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        for origin in ("http://localhost:3000", "http://localhost:3001"):
            response = client.options(
                "/api/health",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == origin


def test_preview_endpoint_serves_same_source_frame_and_clears_on_stop(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        assert client.get("/api/sessions/current/preview").status_code == 404

        started = client.post("/api/sessions/start")
        assert started.status_code == 201
        wait_until(lambda: backend.service.get_preview_jpeg() is not None, timeout=2.0)

        preview = client.get("/api/sessions/current/preview")
        assert preview.status_code == 200
        assert preview.headers["content-type"] == "image/jpeg"
        assert preview.content.startswith(b"\xff\xd8")
        assert preview.headers["x-preview-timestamp"].endswith("Z")
        frame = cv2.imdecode(np.frombuffer(preview.content, np.uint8), cv2.IMREAD_COLOR)
        assert frame is not None
        assert frame.shape == (8, 8, 3)
        assert backend.camera.calls == 1

        stopped = client.post("/api/sessions/stop")
        assert stopped.status_code == 200
        assert client.get("/api/sessions/current/preview").status_code == 404
        assert backend.service.get_preview_jpeg() is None

    assert backend.camera.calls == 1


def test_multiple_start_requests_are_rejected_until_stopped(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        first = client.post("/api/sessions/start")
        assert first.status_code == 201
        first_id = first.json()["id"]

        duplicate = client.post("/api/sessions/start")
        assert duplicate.status_code == 409
        assert first_id in duplicate.json()["detail"]
        assert len(client.get("/api/sessions").json()["sessions"]) == 1
        assert backend.camera.calls == 1
        assert len(backend.processors.instances) == 1

        client.post("/api/sessions/stop")
        client.post("/api/sessions/start")
        client.post("/api/sessions/stop")
        assert backend.camera.calls == 2
        assert len(client.get("/api/sessions").json()["sessions"]) == 2


def test_camera_unavailable_returns_503_and_creates_no_session(tmp_path):
    backend = make_backend(tmp_path, camera_fail=True)
    with TestClient(backend.app) as client:
        response = client.post("/api/sessions/start")
        assert response.status_code == 503
        assert "camera" in response.json()["detail"].lower()
        assert client.get("/api/sessions/current").json() == {
            "active": False,
            "session": None,
        }
        assert client.get("/api/sessions").json()["sessions"] == []
        assert client.get("/api/health").json()["active_session"] is False
    assert backend.camera.calls == 1
    assert backend.processors.instances == []


def test_camera_failure_mid_session_marks_session_error(tmp_path):
    backend = make_backend(
        tmp_path, capture_kwargs={"always_fail": True}, delay=0.0
    )
    with TestClient(backend.app) as client:
        started = client.post("/api/sessions/start")
        assert started.status_code == 201
        session_id = started.json()["id"]

        wait_until(
            lambda: backend.repo.get_session(session_id)["status"] == "error",
            timeout=3.0,
        )
        failed = backend.repo.get_session(session_id)
        assert failed["ended_at"] is not None
        assert backend.camera.captures[0].released is True
        assert client.get("/api/sessions/current").json()["active"] is False
        assert client.post("/api/sessions/stop").status_code == 409


def test_websocket_streams_detection_payload_and_supports_reconnect(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        started = client.post("/api/sessions/start")
        assert started.status_code == 201
        session_id = started.json()["id"]

        with client.websocket_connect("/ws/monitoring") as websocket:
            payload = websocket.receive_json()
        assert payload["type"] == "detection_update"
        assert payload["session_id"] == session_id
        datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))
        assert payload["people_count"] == 2
        assert len(payload["detections"]) == 2
        assert [item["track_id"] for item in payload["detections"]] == [1, 2]
        first, second = payload["detections"]
        assert first == {
            "track_id": 1,
            "activity": "standing",
            "confidence": 0.8,
            "bbox": [10.0, 10.0, 50.0, 100.0],
        }
        assert second == {
            "track_id": 2,
            "activity": "moving",
            "confidence": 0.7,
            "bbox": [60.0, 10.0, 100.0, 100.0],
        }
        wait_until(lambda: backend.hub.subscriber_count == 0, timeout=2.0)

        with client.websocket_connect("/ws/monitoring") as reconnected:
            payload_again = reconnected.receive_json()
        assert payload_again["type"] == "detection_update"
        assert payload_again["session_id"] == session_id
        assert payload_again["people_count"] == 2
        wait_until(lambda: backend.hub.subscriber_count == 0, timeout=2.0)
        client.post("/api/sessions/stop")


def test_sqlite_persistence_and_analytics_endpoint_aggregation(tmp_path):
    backend = make_backend(tmp_path, interval=0.05, delay=0.004)
    with TestClient(backend.app) as client:
        started = client.post("/api/sessions/start")
        assert started.status_code == 201
        session_id = started.json()["id"]

        wait_until(
            lambda: len(backend.repo.get_snapshots(session_id)) >= 2, timeout=4.0
        )
        stopped = client.post("/api/sessions/stop")
        assert stopped.status_code == 200
        snapshots = backend.repo.get_snapshots(session_id)
        assert len(snapshots) >= 2

        response = client.get(f"/api/sessions/{session_id}/analytics")
        assert response.status_code == 200
        body = response.json()
        assert body["session_id"] == session_id
        assert body["session"]["status"] == "stopped"
        summary = body["summary"]
        count = len(snapshots)
        assert summary["snapshot_count"] == count
        assert summary["total_person_observations"] == count * 2
        assert summary["average_people_count"] == 2.0
        assert summary["duration_seconds"] >= 0.0
        assert summary["activity_totals"] == {
            "sitting": 0,
            "standing": count,
            "moving": count,
            "unknown": 0,
        }
        assert summary["activity_percentages"] == {
            "sitting": 0.0,
            "standing": 50.0,
            "moving": 50.0,
            "unknown": 0.0,
        }
        series = body["time_series"]
        assert len(series) == count
        assert [point["timestamp"] for point in series] == [
            snapshot["timestamp"] for snapshot in snapshots
        ]
        for point in series:
            assert point["people_count"] == 2
            assert point["standing"] == 1
            assert point["moving"] == 1
            assert point["sitting"] == 0
            assert point["unknown"] == 0

        missing = client.get("/api/sessions/not-a-session/analytics")
        assert missing.status_code == 404

        with backend.database.connection() as connection:
            row_count = connection.execute(
                "SELECT COUNT(*) FROM activity_snapshots WHERE session_id = ?",
                (session_id,),
            ).fetchone()[0]
        assert row_count == count


def test_session_history_returns_newest_first_with_pagination(tmp_path):
    backend = make_backend(tmp_path)
    with TestClient(backend.app) as client:
        first = client.post("/api/sessions/start").json()["id"]
        client.post("/api/sessions/stop")
        time.sleep(0.01)
        second = client.post("/api/sessions/start").json()["id"]
        client.post("/api/sessions/stop")

        history = client.get("/api/sessions").json()["sessions"]
        assert [item["id"] for item in history] == [second, first]
        assert all(item["status"] == "stopped" for item in history)
        assert all(item["ended_at"] is not None for item in history)

        latest = client.get("/api/sessions", params={"limit": 1}).json()["sessions"]
        assert [item["id"] for item in latest] == [second]
        older = client.get(
            "/api/sessions", params={"limit": 1, "offset": 1}
        ).json()["sessions"]
        assert [item["id"] for item in older] == [first]

        empty_analytics = client.get(f"/api/sessions/{first}/analytics")
        assert empty_analytics.status_code == 200
        assert empty_analytics.json()["summary"]["snapshot_count"] == 0
        assert empty_analytics.json()["time_series"] == []


def test_graceful_shutdown_finalizes_active_session_and_releases_camera(tmp_path):
    backend = make_backend(tmp_path, delay=0.003)
    with TestClient(backend.app) as client:
        started = client.post("/api/sessions/start")
        assert started.status_code == 201
        session_id = started.json()["id"]
        wait_until(lambda: backend.processors.instances[0].calls >= 1, timeout=2.0)
        capture = backend.camera.captures[0]
        assert capture.released is False

    assert capture.released is True
    assert backend.camera.calls == 1
    session = backend.repo.get_session(session_id)
    assert session["status"] == "stopped"
    assert session["ended_at"] is not None
    assert backend.service.get_active_session() is None


def test_blocking_camera_release_cannot_hang_the_caller():
    class BlockingCapture:
        def release(self):
            threading.Event().wait(5.0)

    started = time.monotonic()
    finished = MonitoringService._release_with_timeout(BlockingCapture(), timeout=0.1)
    assert finished is False
    assert time.monotonic() - started < 1.0
