# Smart Attend — Phase 2 Backend

Phase 2 adds a local FastAPI backend around the existing Phase 1 `FrameProcessor`:

- REST API for one active monitoring session at a time (start, stop, current, current preview, history, analytics)
- WebSocket `/ws/monitoring` that streams detection updates (never raw frames or video)
- A read-only camera preview endpoint that returns the latest in-memory frame from the active session; frames are not persisted
- SQLite persistence (`monitoring_sessions`, `activity_snapshots`)
- Aggregated analytics with a snapshot every 5 seconds on the pipeline timeline

Out of scope for Phase 2: frontend, authentication/multi-user, AI insight, school management, RTSP/CCTV/IoT, new model training, appearance re-identification, and storing raw video/images. Labels are posture/movement observations, not measures of attention or learning quality.

## Architecture

```
POST /api/sessions/start
      │ opens capture + builds one FrameProcessor (Phase 1 CV pipeline)
      ▼
MonitoringService ──► CV worker thread (daemon)
      │                   │ process(frame) → tracks, activities, bboxes
      │                   ├─ SnapshotWriter (queue max 64) ──► SQLite activity_snapshots every 5 s
      │                   └─ WebSocketHub.publish_threadsafe ──► /ws/monitoring (latest-only)
      │
      └─ SessionRepository ──► SQLite monitoring_sessions / activity_snapshots

REST reads (current/history/analytics) ──► SessionRepository + AnalyticsEngine
```

Key implementation files:

| File | Responsibility |
|---|---|
| `services/vision/app/api/app.py` | FastAPI factory, lifespan: create service from env, bind/unbind WebSocket hub to the event loop, graceful shutdown |
| `services/vision/app/api/routes.py` | REST endpoints and error-to-HTTP mapping |
| `services/vision/app/api/websocket.py` | `/ws/monitoring`, subscribe/unsubscribe, initial latest payload, disconnect cleanup |
| `services/vision/app/api/schemas.py` | Pydantic request/response and WebSocket payload schemas |
| `services/vision/app/services/monitoring_service.py` | Session lifecycle, CV worker thread, SnapshotWriter, payload building |
| `services/vision/app/services/websocket_hub.py` | Thread-safe bridge from the CV thread to asyncio WebSocket clients |
| `services/vision/app/database/connection.py` | SQLite connection settings and DDL |
| `services/vision/app/database/repository.py` | Session/snapshot CRUD, stale-session recovery, pagination |
| `services/vision/app/analytics/aggregator.py` | Per-snapshot dedupe and aggregated analytics |
| `services/vision/scripts/verify_webcam_integration.py` | Real-webcam end-to-end verification script (REST + WS + SQLite evidence) |

## Running the backend

From `services/vision`:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`.

Start a session with the local webcam:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/sessions/start -H "Content-Type: application/json" -d '{"camera_source": 0}'
```

Stop it:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/sessions/stop
```

Run with a video file instead of a webcam: `{"camera_source": "path\\to\\clip.mp4"}`. The value is passed to the same Phase 1 capture opener and processed by the same `FrameProcessor`.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SMART_ATTEND_DATABASE_PATH` | `services/vision/data/smart_attend.db` | SQLite file; relative paths resolve from `services/vision`; `:memory:` is rejected |
| `SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS` | `5` | Snapshot aggregation interval; must be > 0 |
| `SMART_ATTEND_CAMERA_INDEX` | `0` | Default source when start request omits `camera_source` |
| `SMART_ATTEND_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001` | Comma-separated allowed browser origins; methods are `GET, POST, OPTIONS`; exposes `X-Preview-Timestamp` |
| All existing `SMART_ATTEND_*` Phase 1 variables | see root README | Model path/device/image size, detection, tracking, motion, smoothing thresholds |

`.env.example` at the repository root lists the backend variables as a reference; the app reads process environment variables and does not auto-load `.env` files. Set them in your shell, for example:

```powershell
$env:SMART_ATTEND_DATABASE_PATH = "data/smart_attend.db"
$env:SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS = "5"
```

Run a single uvicorn worker process. The in-memory service lock plus the SQLite partial unique index enforce one active session for this prototype; multi-process deployment is not supported.

## REST API

Base path: `/api`. Errors use FastAPI's `{"detail": "..."}` shape. Timestamps are ISO 8601 UTC strings ending in `Z`.

| Method | Path | Success | Errors / notes |
|---|---|---|---|
| `GET` | `/api/health` | `200` `HealthResponse` | `503` if SQLite is unavailable |
| `POST` | `/api/sessions/start` | `201` `MonitoringSession` | Body optional `{"camera_source": int\|str\|null}`. `409` if a session is already active (detail includes active `session_id`), `503` if camera or pipeline cannot start, `422` for invalid body |
| `POST` | `/api/sessions/stop` | `200` `MonitoringSession` | `409` if no session is active, `500` if the CV worker fails to stop in time |
| `GET` | `/api/sessions/current` | `200` `{"active": bool, "session": MonitoringSession\|null}` | |
| `GET` | `/api/sessions/current/preview` | `200` `image/jpeg` | Latest in-memory frame from the active session; headers `Cache-Control: no-store` and `X-Preview-Timestamp`. `404` if no active session or no frame is available yet |
| `GET` | `/api/sessions` | `200` `{"sessions": [...]}` | Newest first (`started_at DESC, created_at DESC`); query `limit` 1–200 (default 50), `offset` ≥ 0 (default 0) |
| `GET` | `/api/sessions/{session_id}/analytics` | `200` `SessionAnalyticsResponse` | `404` if session not found |

### Models

```json
// MonitoringSession
{
  "id": "uuid",
  "started_at": "2026-12-27T05:23:43.918Z",
  "ended_at": null,
  "status": "active",
  "camera_source": "0",
  "created_at": "2026-12-27T05:23:43.918Z"
}
```

`status` is one of `active`, `stopped`, `error`. Active sessions have `ended_at: null`; finished sessions have a timestamp.

```json
// GET /api/health
{
  "status": "ok",
  "service": "smart-attend-backend",
  "database": "ok",
  "active_session": true,
  "active_session_id": "uuid",
  "timestamp": "2026-12-27T05:23:41.456Z"
}
```

```json
// GET /api/sessions/{id}/analytics
{
  "session_id": "uuid",
  "session": { "...": "MonitoringSession" },
  "summary": {
    "snapshot_count": 2,
    "total_person_observations": 2,
    "average_people_count": 1.0,
    "duration_seconds": 11.448,
    "activity_totals": {"sitting": 0, "standing": 0, "moving": 0, "unknown": 2},
    "activity_percentages": {"sitting": 0.0, "standing": 0.0, "moving": 0.0, "unknown": 100.0}
  },
  "time_series": [
    {
      "timestamp": "2026-12-27T05:23:49.251Z",
      "people_count": 1,
      "sitting": 0,
      "standing": 0,
      "moving": 0,
      "unknown": 1
    }
  ]
}
```

## WebSocket `/ws/monitoring`

- The endpoint sends only derived detections; no frames, images, or video.
- On connect the client receives the latest cached payload immediately if one exists.
- Each payload has `type: "detection_update"`:

```json
{
  "type": "detection_update",
  "timestamp": "2026-12-27T05:23:54.923Z",
  "session_id": "b16dd887-4152-4ac7-a46f-4c1a738196f5",
  "people_count": 1,
  "detections": [
    {
      "track_id": 1,
      "activity": "unknown",
      "confidence": 0.0,
      "bbox": [17.56, 152.35, 627.9, 480.0]
    }
  ]
}
```

- `confidence` is the Phase 1 `activity_confidence` (0.0 for `unknown` in this pipeline); `bbox` is `[x1, y1, x2, y2]` in source-frame pixels; `track_id` is the temporary session-local Phase 1 tracking ID.
- Delivery is **latest-only**: each client has a queue of size 1, so slow clients skip intermediate frames instead of buffering every frame. Publishing from the CV thread never blocks inference and never waits for clients.
- If a track appears more than once in the processor output for one message, only the last entry for that `track_id` is sent in that payload.
- Reconnecting during an active session resumes the live stream; after stop, the cached latest payload is cleared. The server does not queue missed messages while disconnected.
- Updates are produced at pipeline frame rate (measured ~6 updates/s on this CPU), not faster than the CV loop.

## SQLite schema and persistence rules

Database file is created automatically. Every connection enables `PRAGMA foreign_keys = ON` and `PRAGMA busy_timeout = 5000`; initialization sets `PRAGMA journal_mode = WAL`.

```sql
CREATE TABLE IF NOT EXISTS monitoring_sessions (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('active', 'stopped', 'error')),
    camera_source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK (
        (status = 'active' AND ended_at IS NULL)
        OR (status IN ('stopped', 'error') AND ended_at IS NOT NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_monitoring_sessions_single_active
    ON monitoring_sessions(status) WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_monitoring_sessions_started_at
    ON monitoring_sessions(started_at DESC, created_at DESC);

CREATE TABLE IF NOT EXISTS activity_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES monitoring_sessions(id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    people_count INTEGER NOT NULL CHECK (people_count >= 0),
    sitting_count INTEGER NOT NULL CHECK (sitting_count >= 0),
    standing_count INTEGER NOT NULL CHECK (standing_count >= 0),
    moving_count INTEGER NOT NULL CHECK (moving_count >= 0),
    unknown_count INTEGER NOT NULL CHECK (unknown_count >= 0),
    CHECK (
        people_count = sitting_count + standing_count + moving_count + unknown_count
    )
);

CREATE INDEX IF NOT EXISTS idx_activity_snapshots_session_time
    ON activity_snapshots(session_id, timestamp, id);
```

Persistence rules:

- **No raw video, images, keypoints, bbox coordinates, or track IDs are stored in SQLite.** `activity_snapshots` holds only counts per activity for a timestamp.
- **Snapshot cadence:** every 5 seconds by default on the pipeline timeline. For video files the timeline is `frame_index / video_fps` when the file reports a valid FPS (≤ 240); for webcams it is elapsed monotonic time since the worker started. A snapshot is written only when the timeline reaches the next interval boundary; there is no special partial snapshot on stop. Sessions shorter than the interval therefore have `snapshot_count: 0` and zeroed analytics. Frames are not repeated just to fill intervals.
- **Aggregation:** within each sample, detections are deduplicated by `track_id` keeping the last occurrence, then counted into `sitting`, `standing`, `moving`, `unknown`. This prevents one person being counted twice in a snapshot if the smoother emits duplicate track IDs.
- **Snapshot writer:** a dedicated thread with a bounded queue (64). If SQLite falls behind, new snapshots are dropped rather than blocking the CV thread or WebSocket publication.
- **One active session:** enforced by the service lock/state and by the partial unique index. `start` opens the camera and constructs the CV processor before inserting the session; if the insert conflicts or setup fails, the capture is released and no session is left active.
- **End states:** camera read failure with no frames for 30 consecutive attempts on a live webcam marks the session `error`; a video file reaching EOF ends as `stopped`; explicit stop or graceful shutdown ends as `stopped`. A failed webcam start or unavailable pipeline returns `503` and creates no session.
- **Stale sessions:** on service initialization, sessions left `active` in SQLite are marked `stopped` with an end timestamp (recovery for an unclean crash).
- **Stopping:** the API sets a stop event and joins the CV thread (5 s), then attempts a bounded camera release (2 s wait, release itself runs on a helper thread) if the driver blocks in read. If the worker still cannot stop, the API returns `500` instead of hanging indefinitely.

## Analytics definitions

Computed on read from persisted snapshots; values are not fabricated for empty sessions.

| Field | Definition |
|---|---|
| `snapshot_count` | Number of `activity_snapshots` rows for the session |
| `total_person_observations` | Sum of `people_count` over snapshots (can exceed distinct people; it is the sum of per-snapshot counts) |
| `average_people_count` | `total_person_observations / snapshot_count`, or `0.0` when no snapshots |
| `duration_seconds` | `ended_at - started_at` for finished sessions; `now - started_at` while active; clamped to ≥ 0 |
| `activity_totals` | Sum of sitting/standing/moving/unknown counts over snapshots |
| `activity_percentages` | Each total / `total_person_observations` × 100, rounded to 2 decimals; all `0.0` when there are no person observations |
| `time_series` | Snapshots ordered by timestamp then id, each as `{timestamp, people_count, sitting, standing, moving, unknown}`; no interpolation or extra points |

Snapshots are independent samples; `total_person_observations` is not a unique-person count across the session. These metrics describe posture/movement labels only and must not be presented as attention, concentration, or learning-quality indicators.

## Lifecycle summary

1. Startup: database initialized, stale active sessions recovered, service attached to app state, WebSocket hub bound to the event loop.
2. `POST /api/sessions/start`: validate one-active rule, open webcam/video, build `FrameProcessor` (loads YOLO11n-pose once), insert active session row, start CV worker thread.
3. Worker loop: read frame → `process` → publish latest detection payload to WebSocket hub → when the timeline reaches the next 5 s boundary, enqueue a snapshot for `SnapshotWriter`.
4. `POST /api/sessions/stop`: set stop event, join worker, ensure snapshot writer thread and queue are flushed/closed, mark session `stopped`, release camera, clear cached latest payload.
5. App shutdown: stop any active session (recorded as `stopped`), join writer, release capture, unbind hub loop.

## Important limitations

- No authentication or multi-user isolation; intended for local development only.
- One process and one active session only. Running multiple uvicorn workers is unsupported.
- If SQLite is slow, snapshots may be dropped by design to keep inference and WebSockets non-blocking.
- A webcam driver call (`read`/`release`) can block inside OpenCV on Windows; stop is bounded (roughly 7 s before a `500`), and release is isolated on a helper thread so the HTTP request itself does not hang forever.
- Analytics are counts over 5 s snapshots, not continuous measurements or unique attendance.
- All Phase 1 CV limitations remain: posture/movement heuristics, occlusion ID loss, translation-only pan compensation, ~5–8 FPS CPU-only.
- No frames or video are persisted; only counts per snapshot and session metadata are stored.

## Verification

### Automated tests

From `services/vision`:

```powershell
python -m pytest -q
```

Result at the end of Phase 2: **54 passed** (29 Phase 1 + 25 Phase 2). After Phase 4 the full suite is **72 passed** (adds 18 insight tests; see root `README.md` and `docs/phase4-insights.md`). Phase 2 coverage includes:

- `tests/test_backend_database.py`: file-only database, schema tables/indexes/foreign keys/pragmas, single-active constraint, cascade, ordering, stale recovery.
- `tests/test_backend_analytics.py`: duplicate track dedupe, unknown activity handling, snapshot column contract, summary/time-series calculations, empty session zeros, latest-only WebSocket hub.
- `tests/test_backend_api.py`: health, default app factory from env, start/stop single pipeline, repeated start `409`, unavailable camera `503`, mid-session camera failure → `error`, WebSocket payload/reconnect/cleanup, SQLite persistence + analytics endpoint, history pagination, graceful shutdown, bounded camera release, CORS, and the current camera preview endpoint.
- Phase 1 test files continue to pass unchanged.

### Real webcam integration evidence

Script: `services/vision/scripts/verify_webcam_integration.py`. It launches uvicorn in a child process with a temporary SQLite database, starts a session on real webcam index 0, connects to `/ws/monitoring`, collects updates for 11 s, stops the session, queries analytics/history, then shuts the server down. It stores no frames or video.

Command (from `services/vision`):

```powershell
python scripts\verify_webcam_integration.py --duration 11 --output "D:\projects\smart-attend\docs\phase2-webcam-evidence.json"
```

Actual result saved in `docs/phase2-webcam-evidence.json` (run started `2026-12-27T05:23:33Z`, this machine):

| Check | Actual result |
|---|---|
| Health before start | `200`, `status: ok`, `database: ok`, `active_session: false` |
| Start webcam index 0 | `201`, session `b16dd887-4152-4ac7-a46f-4c1a738196f5`, status `active` |
| WebSocket updates | 67 `detection_update` payloads in ~11 s, `people_count` 1 at first and last sampled payload |
| Payload content | `track_id: 1`, `activity: "unknown"`, `confidence: 0.0`, bbox ~`[11, 138, 627, 480]` |
| Stop | `200`, status `stopped`, ended `2026-12-27T05:23:55.366Z`; no active session afterward |
| History | 1 session persisted |
| Snapshots | 2 rows/timestamps (`05:23:49.251Z`, `05:23:54.312Z`), people_count 1 each |
| Analytics | `snapshot_count: 2`, `total_person_observations: 2`, `average_people_count: 1.0`, `duration_seconds: 11.448`, `unknown: 2` (100%), `time_series` 2 points |
| Server shutdown log | `Application shutdown complete` (script sets `server_shutdown_graceful: true`) |
| Raw frames stored | `false` |

Notes on this actual run: the person was visible only as an upper-body close-up at the edge of the frame, so the pose classifier withheld a posture label (`unknown`), which is the intended conservative behavior. An earlier webcam run from the same script had nobody in frame and produced `people_count: 0`, 83 updates, 2 snapshots with zero observations; both runs are real observations, not fabricated detections. On Windows the script stops uvicorn with `CTRL_BREAK_EVENT`, so the child process exit code is 3 even though uvicorn logged a clean `Application shutdown complete`; session-level graceful shutdown is also covered by the pytest test.

The webcam scene is uncontrolled; it demonstrates end-to-end integration and real persisted counts, not detection accuracy or multi-person behavior.
