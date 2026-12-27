"""Monitoring session lifecycle: camera, CV worker, snapshots, and analytics.

Only one monitoring session can run at a time. Camera capture and CV inference
run on a dedicated worker thread; SQLite snapshot writes use separate short
connections on a writer thread so persistence never blocks inference.
"""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import cv2

from app.analytics.aggregator import ACTIVITY_LABELS, AnalyticsEngine, utc_now_iso
from app.config import VISION_ROOT, VisionConfig
from app.database.connection import Database
from app.database.repository import ActiveSessionConflict, SessionRepository
from app.main import FrameProcessor, open_capture
from app.services.websocket_hub import WebSocketHub

logger = logging.getLogger(__name__)

DEFAULT_SNAPSHOT_INTERVAL_SECONDS = 5.0
DEFAULT_DATABASE_PATH = VISION_ROOT / "data" / "smart_attend.db"
_QUEUE_SENTINEL = object()


class MonitoringError(Exception):
    """Base error for monitoring lifecycle problems."""


class SessionAlreadyActive(MonitoringError):
    def __init__(self, session_id: str | None = None) -> None:
        super().__init__("A monitoring session is already active")
        self.session_id = session_id


class NoActiveSession(MonitoringError):
    def __init__(self) -> None:
        super().__init__("No active monitoring session")


class CameraUnavailableError(MonitoringError):
    """The camera/source could not be opened or stopped producing frames."""


class PipelineUnavailableError(MonitoringError):
    """The CV pipeline could not be initialized."""


class SnapshotWriter:
    """Ordered background SQLite writes for periodic snapshots."""

    def __init__(self, repository: SessionRepository) -> None:
        self._repository = repository
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=64)
        self._lock = threading.Lock()
        self._closed = False
        self.dropped = 0
        self.errors = 0
        self._thread = threading.Thread(
            target=self._run, name="smart-attend-snapshot-writer", daemon=True
        )
        self._thread.start()

    def submit(self, snapshot: dict[str, Any]) -> bool:
        with self._lock:
            if self._closed:
                return False
            try:
                self._queue.put_nowait(snapshot)
                return True
            except queue.Full:
                self.dropped += 1
                logger.warning("Snapshot queue full; dropping snapshot to protect CV loop")
                return False

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is _QUEUE_SENTINEL:
                    return
                try:
                    self._repository.insert_snapshot(item)
                except Exception:
                    self.errors += 1
                    logger.exception("Failed to persist activity snapshot")
            finally:
                self._queue.task_done()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        try:
            self._queue.put(_QUEUE_SENTINEL, timeout=5.0)
        except queue.Full:
            logger.error("Snapshot queue stayed full; writer may not flush cleanly")
        self._thread.join(timeout=5.0)
        if self._thread.is_alive():
            logger.error("Snapshot writer thread did not stop in time")


@dataclass(eq=False)
class _Runtime:
    session_id: str
    capture: Any
    processor: Any
    writer: SnapshotWriter
    stop_event: threading.Event
    thread: threading.Thread | None = None
    error: BaseException | None = None
    finished: bool = False


class MonitoringService:
    def __init__(
        self,
        *,
        repository: SessionRepository,
        config: VisionConfig,
        hub: WebSocketHub | None = None,
        snapshot_interval_seconds: float = DEFAULT_SNAPSHOT_INTERVAL_SECONDS,
        camera_opener: Callable[[int | str], Any] = open_capture,
        processor_factory: Callable[[VisionConfig], Any] = FrameProcessor,
        analytics: AnalyticsEngine | None = None,
    ) -> None:
        if snapshot_interval_seconds <= 0.0:
            raise ValueError("snapshot_interval_seconds must be positive")
        self._repository = repository
        self._config = config
        self._hub = hub or WebSocketHub()
        self._snapshot_interval_seconds = float(snapshot_interval_seconds)
        self._camera_opener = camera_opener
        self._processor_factory = processor_factory
        self._analytics = analytics or AnalyticsEngine()
        self._lock = threading.RLock()
        self._runtime: _Runtime | None = None
        self._preview_lock = threading.Lock()
        self._preview_frame: Any | None = None
        self._preview_timestamp: str | None = None
        self._repository.recover_stale_sessions(utc_now_iso())

    @classmethod
    def from_env(cls, hub: WebSocketHub | None = None) -> "MonitoringService":
        config = VisionConfig.from_env()
        raw_db_path = os.environ.get("SMART_ATTEND_DATABASE_PATH")
        if raw_db_path and raw_db_path.strip():
            db_path = Path(raw_db_path).expanduser()
            if not db_path.is_absolute():
                db_path = VISION_ROOT / db_path
        else:
            db_path = DEFAULT_DATABASE_PATH
        raw_interval = os.environ.get(
            "SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS", str(DEFAULT_SNAPSHOT_INTERVAL_SECONDS)
        )
        try:
            interval = float(raw_interval)
        except ValueError as exc:
            raise ValueError(
                f"SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS must be a number, got {raw_interval!r}"
            ) from exc
        if interval <= 0.0:
            raise ValueError("SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS must be positive")
        repository = SessionRepository(Database(db_path))
        return cls(
            repository=repository,
            config=config,
            hub=hub,
            snapshot_interval_seconds=interval,
        )

    @property
    def hub(self) -> WebSocketHub:
        return self._hub

    @property
    def repository(self) -> SessionRepository:
        return self._repository

    def ping(self) -> bool:
        return self._repository.ping()

    def list_sessions(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        return self._repository.list_sessions(limit=limit, offset=offset)

    def get_active_session(self) -> dict[str, Any] | None:
        return self._repository.get_active_session()

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        return self._repository.get_session(session_id)

    def get_analytics(self, session_id: str) -> dict[str, Any] | None:
        session = self._repository.get_session(session_id)
        if session is None:
            return None
        snapshots = self._repository.get_snapshots(session_id)
        return self._analytics.analyze(session, snapshots, now=utc_now_iso())

    def _update_preview(self, frame: Any, timestamp: str) -> None:
        try:
            copied = frame.copy()
        except Exception:
            return
        with self._preview_lock:
            self._preview_frame = copied
            self._preview_timestamp = timestamp

    def _clear_preview(self) -> None:
        with self._preview_lock:
            self._preview_frame = None
            self._preview_timestamp = None

    def get_preview_jpeg(self) -> tuple[bytes, str] | None:
        with self._preview_lock:
            frame = self._preview_frame
            timestamp = self._preview_timestamp
        if frame is None or timestamp is None:
            return None
        try:
            encoded, buffer = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82]
            )
        except Exception:
            logger.exception("Failed to encode camera preview frame")
            return None
        if not encoded:
            return None
        return buffer.tobytes(), timestamp

    @staticmethod
    def _safe_release(capture: Any) -> None:
        if capture is None:
            return
        try:
            capture.release()
        except Exception:
            logger.exception("Failed to release camera capture")

    @staticmethod
    def _release_with_timeout(capture: Any, timeout: float = 2.0) -> bool:
        if capture is None:
            return True
        releaser = threading.Thread(
            target=MonitoringService._safe_release,
            args=(capture,),
            name="smart-attend-camera-release",
            daemon=True,
        )
        releaser.start()
        releaser.join(timeout)
        return not releaser.is_alive()

    @staticmethod
    def _video_fps(capture: Any, source: int | str) -> float:
        if not isinstance(source, str):
            return 0.0
        getter = getattr(capture, "get", None)
        if not callable(getter):
            return 0.0
        try:
            fps = float(getter(cv2.CAP_PROP_FPS))
        except Exception:
            return 0.0
        return fps if 0.0 < fps <= 240.0 else 0.0

    def start_session(self, source: int | str | None = None) -> dict[str, Any]:
        with self._lock:
            runtime = self._runtime
            if runtime is not None:
                if runtime.thread is not None and runtime.thread.is_alive():
                    active = self._repository.get_active_session()
                    raise SessionAlreadyActive(active["id"] if active else runtime.session_id)
                self._runtime = None

            active = self._repository.get_active_session()
            if active is not None:
                raise SessionAlreadyActive(active["id"])

            chosen: int | str = self._config.camera_index if source is None else source
            if isinstance(chosen, str):
                stripped = chosen.strip()
                if not stripped:
                    raise CameraUnavailableError("camera_source must not be empty")
                chosen = int(stripped) if stripped.lstrip("-").isdigit() else stripped

            try:
                capture = self._camera_opener(chosen)
            except Exception as exc:
                raise CameraUnavailableError(str(exc)) from exc

            try:
                try:
                    processor = self._processor_factory(self._config)
                except Exception as exc:
                    raise PipelineUnavailableError(
                        f"Could not initialize CV pipeline: {exc}"
                    ) from exc

                fps = self._video_fps(capture, chosen)
                started_at = utc_now_iso()
                session_id = str(uuid.uuid4())
                try:
                    session = self._repository.create_session(
                        session_id=session_id,
                        started_at=started_at,
                        camera_source=str(chosen),
                        created_at=started_at,
                    )
                except ActiveSessionConflict as exc:
                    raise SessionAlreadyActive(exc.active_session_id) from exc
            except Exception:
                self._safe_release(capture)
                raise

            writer: SnapshotWriter | None = None
            try:
                writer = SnapshotWriter(self._repository)
                runtime = _Runtime(
                    session_id=session_id,
                    capture=capture,
                    processor=processor,
                    writer=writer,
                    stop_event=threading.Event(),
                )
                thread = threading.Thread(
                    target=self._run_session,
                    args=(runtime, chosen, fps),
                    name=f"smart-attend-cv-{session_id[:8]}",
                    daemon=True,
                )
                runtime.thread = thread
                self._hub.clear_latest()
                self._clear_preview()
                self._runtime = runtime
                thread.start()
            except Exception as exc:
                self._runtime = None
                if writer is not None:
                    writer.close()
                self._safe_release(capture)
                self._hub.clear_latest()
                self._clear_preview()
                try:
                    self._repository.end_session(
                        session_id, ended_at=utc_now_iso(), status="error"
                    )
                except Exception:
                    logger.exception("Failed to mark session as error after start failure")
                raise MonitoringError("Failed to start monitoring worker") from exc

            return session

    def stop_session(self) -> dict[str, Any]:
        with self._lock:
            runtime = self._runtime
            active = self._repository.get_active_session()

            if runtime is None:
                if active is None:
                    raise NoActiveSession()
                ended = self._repository.end_session(
                    active["id"], ended_at=utc_now_iso(), status="stopped"
                )
                if ended is None:
                    raise NoActiveSession()
                return ended

            if runtime.thread is None or not runtime.thread.is_alive():
                self._runtime = None
                if active is None:
                    raise NoActiveSession()
                ended = self._repository.end_session(
                    active["id"], ended_at=utc_now_iso(), status="stopped"
                )
                if ended is None:
                    raise NoActiveSession()
                return ended

            runtime.stop_event.set()
            runtime.thread.join(timeout=5.0)
            if runtime.thread.is_alive():
                self._release_with_timeout(runtime.capture)
                runtime.thread.join(timeout=2.0)
            if runtime.thread.is_alive():
                raise MonitoringError("Monitoring worker did not stop in time")

            self._runtime = None
            session = self._repository.get_session(runtime.session_id)
            if session is None:
                raise RuntimeError("Stopped session record disappeared")
            if session["status"] == "error":
                raise NoActiveSession()
            if session["status"] == "active":
                session = self._repository.end_session(
                    session["id"], ended_at=utc_now_iso(), status="stopped"
                ) or session
            return session

    def shutdown(self) -> None:
        try:
            with self._lock:
                runtime = self._runtime
                if runtime is not None and runtime.thread is not None and runtime.thread.is_alive():
                    runtime.stop_event.set()
                    runtime.thread.join(timeout=5.0)
                    if runtime.thread.is_alive():
                        self._release_with_timeout(runtime.capture)
                        runtime.thread.join(timeout=2.0)
                active = self._repository.get_active_session()
                if active is not None:
                    self._repository.end_session(
                        active["id"], ended_at=utc_now_iso(), status="stopped"
                    )
                self._runtime = None
        except Exception:
            logger.exception("Error during monitoring service shutdown")

    def _run_session(
        self, runtime: _Runtime, source: int | str, video_fps: float
    ) -> None:
        status = "stopped"
        frame_index = 0
        consecutive_failures = 0
        last_snapshot_at = 0.0
        clock_start = time.monotonic()

        try:
            while not runtime.stop_event.is_set():
                ok, frame = runtime.capture.read()
                if not ok or frame is None:
                    if isinstance(source, int):
                        consecutive_failures += 1
                        if consecutive_failures >= 30:
                            raise CameraUnavailableError(
                                "Webcam stopped returning frames (disconnected or blocked)."
                            )
                        runtime.stop_event.wait(0.01)
                        continue
                    break
                consecutive_failures = 0

                if video_fps > 0.0:
                    timeline = frame_index / video_fps
                else:
                    timeline = time.monotonic() - clock_start

                detections = runtime.processor.process(frame, timeline)
                self._update_preview(frame, utc_now_iso())

                if timeline - last_snapshot_at >= self._snapshot_interval_seconds:
                    snapshot = self._analytics.build_snapshot(
                        runtime.session_id, utc_now_iso(), detections
                    )
                    runtime.writer.submit(snapshot)
                    last_snapshot_at = timeline

                payload = self._build_payload(runtime.session_id, detections)
                self._hub.publish_threadsafe(payload)
                frame_index += 1
        except CameraUnavailableError as exc:
            status = "error"
            runtime.error = exc
            logger.warning("Monitoring session ended: %s", exc)
        except Exception as exc:
            status = "error"
            runtime.error = exc
            logger.exception("Monitoring session failed")
        finally:
            self._safe_release(runtime.capture)
            runtime.writer.close()
            self._hub.clear_latest()
            self._clear_preview()
            try:
                self._repository.end_session(
                    runtime.session_id, ended_at=utc_now_iso(), status=status
                )
            except Exception:
                logger.exception("Failed to finalize monitoring session")
            runtime.finished = True

    def _build_payload(self, session_id: str, detections: Any) -> dict[str, Any]:
        unique = self._analytics.unique_detections(detections)
        counts = self._analytics.summarize_detections(unique)
        serialized = []
        for detection in unique:
            activity = detection.activity
            if activity not in ACTIVITY_LABELS:
                activity = "unknown"
            serialized.append(
                {
                    "track_id": int(detection.track_id),
                    "activity": activity,
                    "confidence": round(float(detection.activity_confidence), 3),
                    "bbox": [round(float(value), 2) for value in detection.bbox],
                }
            )
        return {
            "type": "detection_update",
            "timestamp": utc_now_iso(),
            "session_id": session_id,
            "people_count": counts["people_count"],
            "detections": serialized,
        }
