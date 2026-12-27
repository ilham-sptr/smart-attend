# Smart Attend — System Architecture

Date: 2026-12-27
Scope: implemented MVP (Phase 1–4), as verified in `docs/phase5-final-verification.md`.

## 1. Purpose and design principles

Smart Attend is a local, single-user classroom activity monitor for teachers. It turns a camera feed into posture/movement counts, stores only aggregate snapshots, shows a dashboard, and optionally generates a teacher-facing summary from those aggregate metrics using an OpenRouter-compatible AI provider (free router by default).

Design principles:

- **Local-first and minimal:** one Next.js app, one FastAPI process, one SQLite file, one active camera session.
- **No identity inference:** no facial recognition, emotion recognition, or student profiles. Track IDs are temporary, session-local, and never stored.
- **Data minimisation:** raw frames stay in memory; SQLite stores only session metadata and 5-second aggregate counts.
- **Grounded AI:** the AI provider receives aggregate metrics only, never frames, keypoints, bounding boxes, track IDs, or identities. Provider/model details stay server-side and are hidden from the dashboard and API response.
- **Advisory output:** posture/movement labels and AI notes support teacher observation; they are not attendance, attention, or learning-quality judgements.

## 2. Actual deployment topology

```
┌──────────────────────────────────────────────┐
│ Browser (teacher)                            │
│ Next.js dashboard at localhost:3000 or :3001 │
└───────────────┬──────────────────────────────┘
                │ REST + WebSocket (local network / loopback)
                │ CORS allow-list (defaults: localhost/127.0.0.1 :3000, :3001)
┌───────────────▼──────────────────────────────┐
│ FastAPI backend (services/vision, :8000)     │
│  REST API  /api/*                            │
│  WebSocket /ws/monitoring (detection only)   │
│  MonitoringService (one active session)      │
│   ├─ CV worker thread: OpenCV capture →      │
│   │   YOLO11n-pose → posture/motion → smooth │
│   ├─ SnapshotWriter thread → SQLite          │
│   └─ in-memory preview frame (JPEG on poll)  │
└───────┬───────────────────────────┬──────────┘
        │ SQLite file               │ HTTPS (only POST insight, explicit user action)
        ▼                           ▼
  services/vision/data/        OpenRouter-compatible AI API
  smart_attend.db              aggregate metrics only (default free router)
```

**Important deviation from the PRD sketch:** the PRD sketched a browser camera client sending frames to the backend. The implemented MVP opens the webcam/video file **on the backend machine** (`POST /api/sessions/start`), streams detection metadata over WebSocket, and exposes the latest frame as a read-only JPEG preview that the browser polls. The browser does not open its own camera. This keeps frames out of browser-to-backend transport and matches the local demo topology, but it means the camera must be attached to the machine running FastAPI.

## 3. Components

### 3.1 Computer vision pipeline (`services/vision/app`)

| Component | File | Responsibility |
|---|---|---|
| Configuration | `config.py` | Env-driven thresholds, camera index, model path, device, image size |
| Capture / CLI loop | `main.py` | Phase 1 OpenCV loop, overlay rendering, `FrameProcessor` (capture → detect → pose → classify → smooth) |
| Person detector | `core/detector.py` | Ultralytics YOLO11n Pose; returns boxes, detection confidence, 17 COCO keypoints |
| Pose estimator | `core/pose_estimator.py` | Normalises/validates keypoints, visibility threshold, skeleton edges |
| Activity classifier | `core/activity_classifier.py` | Rule-based `sitting` / `standing` / `unknown` from torso/hip/knee/ankle geometry |
| Camera motion | `core/camera_motion.py` | Background optical-flow translation estimate for pan compensation |
| Temporal smoother | `core/temporal_smoother.py` | IoU + constant-velocity tracking, motion compensation, confidence-weighted time-window voting; emits temporary `track_id`, `moving` with hysteresis |
| Phase 1 demo | `python -m app.main` | Standalone OpenCV window, summary on exit |

Labels are conservative: missing/partial legs, close sitting-vs-standing scores, or low confidence yield `unknown`. `moving` requires speed above threshold (body heights/second) after camera-motion compensation. No attention, emotion, or identity inference exists in the pipeline.

### 3.2 Backend API (`services/vision/app/api`)

| Component | File | Responsibility |
|---|---|---|
| App factory | `api/app.py` | FastAPI app, lifespan (build service from env, bind/unbind WebSocket hub, graceful shutdown), CORS |
| REST routes | `api/routes.py` | Health, session start/stop/current/preview/list/analytics, insight get/generate; maps errors to HTTP |
| WebSocket | `api/websocket.py` | `/ws/monitoring`; sends latest cached detection payload on connect, then latest-only updates |
| Schemas | `api/schemas.py` | Pydantic request/response and payload validation |
| Monitoring service | `services/monitoring_service.py` | Single-session lifecycle, CV worker thread, preview buffer, snapshot scheduling, payload building |
| WebSocket hub | `services/websocket_hub.py` | Thread-safe bridge from CV thread to asyncio clients; per-client queue size 1 |
| Insight service | `services/insight_service.py` | Deterministic data-quality gate, prompt builder, OpenRouter-compatible HTTP call via stdlib `urllib`, JSON/Pydantic validation, persistence |

### 3.3 Persistence (`services/vision/app/database`)

SQLite database (default `services/vision/data/smart_attend.db`, ignored by Git; WAL mode, foreign keys on, busy timeout 5 s). All queries use parameterised statements.

| Table | Stored fields | Privacy note |
|---|---|---|
| `monitoring_sessions` | `id`, `started_at`, `ended_at`, `status` (`active`/`stopped`/`error`), `camera_source`, `created_at` | `camera_source` is a webcam index or user-supplied video path (local only) |
| `activity_snapshots` | `session_id`, `timestamp`, `people_count`, `sitting_count`, `standing_count`, `moving_count`, `unknown_count` | Aggregate counts only; no frames, keypoints, boxes, or track IDs |
| `session_insights` | `session_id` (unique), `created_at`, `model`, `content_json` | Latest AI note per session; replaced on regeneration; cascades on session delete |

A partial unique index enforces at most one `active` session. Stale active sessions are marked `stopped` on startup.

### 3.4 Analytics (`services/vision/app/analytics/aggregator.py`)

- `build_snapshot`: deduplicates detections by `track_id` (last wins), counts per activity, builds a snapshot row.
- `analyze`: computes summary (`snapshot_count`, `total_person_observations`, `average_people_count`, `duration_seconds`, activity totals/percentages) and ordered `time_series`; empty sessions yield zeroed metrics with no fabricated points.
- Snapshots are taken every 5 s of pipeline time by default (monotonic time for webcams, `frame_index / fps` for video files); no partial snapshot on stop.
- Counts are per-snapshot observations, **not unique people** across the session.

### 3.5 Frontend (`frontend/`)

Next.js 16 App Router (JavaScript only), React 19, Tailwind CSS 4, shadcn/ui/Radix primitives, Lucide icons, Recharts.

| Part | Files | Responsibility |
|---|---|---|
| Page shell | `src/app/page.js`, `layout.js`, `globals.css` | Renders dashboard |
| Orchestrator | `components/dashboard/dashboard.jsx` | Shared selected-session state, composes sections |
| Live monitoring | `live-monitoring.jsx`, `preview-stage.jsx`, `useMonitoringSocket.js`, `usePreviewFrame.js` | Health/WS/session status, Start/Stop, polled JPEG preview with bbox overlay, live counts |
| Activity overview | `activity-overview.jsx` | Latest frame-level sample (people + per-activity counts) |
| Analytics | `activity-analytics.jsx`, `analytics-charts.jsx`, `useSessionAnalytics.js`, `useSessionSummaries.js` | Session filter, summary, donut + trend charts, pagination |
| Session history | `session-history.jsx` | Persisted sessions, duration/status, selection, refresh, load more |
| AI insights | `insights-panel.jsx`, `useSessionInsight.js` | Quality badge, blocking reasons, generate/regenerate, validated insight display, advisory disclaimer |
| API client | `lib/api.js` | Base URL/WS/preview URL derivation, timeouts, error mapping |
| UI primitives | `components/ui/*` | Buttons, cards, badges, tables, selects, alerts, skeleton, tooltip |

Default backend URL is `http://127.0.0.1:8000` (`NEXT_PUBLIC_BACKEND_URL`); WebSocket URL is derived (`ws://.../ws/monitoring`). No AI provider key, provider name, or model name exists in the frontend.

## 4. Request and data flows

### 4.1 Start monitoring

1. Teacher clicks **Start** → `POST /api/sessions/start`.
2. `MonitoringService` enforces the single-active rule, opens the camera/video, builds `FrameProcessor` (loads YOLO11n-pose once), inserts an `active` session row, starts the CV worker thread.
3. Worker loop: `capture.read()` → `FrameProcessor.process(frame, timeline)` → copy frame to in-memory preview buffer → publish detection payload to WebSocket hub → whenever the 5 s timeline boundary is reached, enqueue an aggregate snapshot for `SnapshotWriter`.
4. `SnapshotWriter` inserts counts into `activity_snapshots` on its own thread with a bounded queue (64, drops on backpressure to protect inference).

### 4.2 Live dashboard updates

```
                REST: GET /api/sessions/current/preview (polled JPEG, no-store)
Browser  ◄────────────────────────────────────────────── FastAPI (in-memory frame)
   ▲
   │ WebSocket /ws/monitoring: {type:"detection_update", timestamp, session_id,
   │                            people_count, detections:[{track_id, activity,
   │                            confidence, bbox}]}  (latest-only)
   └───────────────────────────────────────────────────── FastAPI
```

Overlay coordinates are scaled in the browser from source-frame bbox coordinates to the displayed preview. Reconnect during an active session resumes the latest stream; after stop, the cached payload and preview are cleared.

### 4.3 Stop monitoring

1. `POST /api/sessions/stop` sets the stop event, joins the CV thread (5 s), attempts a bounded camera release if needed, marks the session `stopped`, clears preview/latest payload.
2. If the session ended in `error` (e.g., camera disconnected), stop returns `409 No active monitoring session.`

### 4.4 Analytics and history

- `GET /api/sessions?limit&offset` returns sessions newest first.
- `GET /api/sessions/{id}/analytics` computes summary/time series from stored snapshots; `404` for unknown session.
- Dashboard loads analytics when the selected session changes and refreshes the live selected session.

### 4.5 AI insight flow

```
POST /api/sessions/{id}/insights
  → load session + snapshots → AnalyticsEngine.analyze
  → deterministic data quality (min 2 snapshots, ≥1 person observation, ≥5 s)
      ├─ insufficient → 422 (no provider call)
      └─ sufficient
           ├─ no key → 503 (no provider call)
           └─ build prompt: totals, percentages, duration, snapshot trend (≤120 latest points)
                → OpenRouter-compatible chat completions (stdlib urllib, Bearer auth,
                   hidden attribution header, temperature 0.2, max_tokens 4096,
                   reasoning effort minimal, timeout 60 s)
                → extract message content → parse JSON (fences tolerated)
                → InsightContent schema validation
                    ├─ failure → 502 (nothing persisted; generic client message)
                    └─ success → upsert session_insights (stores model internally)
                                  → 200 response (model/provider omitted)
```

`GET /api/sessions/{id}/insights` returns stored insight (or `null`) plus current data quality and `can_generate`. The prompt explicitly forbids inventing numbers, claiming to see images, inferring attention/emotion/intent, identifying students, and treating observation counts as unique students. The stored internal `model` column is for backend audit only; API responses and dashboard copy omit provider/model identity and use generic "AI" wording.

## 5. API surface

Base `/api`; errors use `{"detail": "..."}`; timestamps ISO 8601 UTC `Z`.

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | DB + active-session health; `503` if DB unavailable |
| POST | `/api/sessions/start` | Optional `{"camera_source": int\|str\|null}`; `201`; `409` already active; `503` camera/pipeline; `422` invalid body |
| POST | `/api/sessions/stop` | `200`; `409` no active session; `500` worker not stopped in time |
| GET | `/api/sessions/current` | `{"active": bool, "session": ...}` |
| GET | `/api/sessions/current/preview` | `image/jpeg`, `Cache-Control: no-store`, `X-Preview-Timestamp`; `404` if no active frame |
| GET | `/api/sessions` | `limit` 1–200 (default 50), `offset` ≥0 |
| GET | `/api/sessions/{id}/analytics` | Summary + time series; `404` unknown |
| GET | `/api/sessions/{id}/insights` | `200` stored insight/data quality; `404` unknown |
| POST | `/api/sessions/{id}/insights` | `200`; `404`; `422` insufficient data; `502` provider/validation failure; `503` key missing |
| WS | `/ws/monitoring` | Server-push `detection_update` only; no frames/commands |

## 6. Configuration and runtime

- **Backend:** `SMART_ATTEND_DATABASE_PATH`, `SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS`, `SMART_ATTEND_CAMERA_INDEX`, `SMART_ATTEND_CORS_ORIGINS`, `SMART_ATTEND_OPENROUTER_API_KEY` (fallback `OPENROUTER_API_KEY`), `SMART_ATTEND_OPENROUTER_MODEL` (default `openrouter/free`), `SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS`, `SMART_ATTEND_OPENROUTER_BASE_URL`, plus Phase 1 CV variables (see root `README.md`).
- **Frontend:** `NEXT_PUBLIC_BACKEND_URL` (default `http://127.0.0.1:8000`).
- `.env` files are not auto-loaded by the backend; export variables or use a process manager. Set `frontend/.env.local` for Next.js (from `frontend/.env.example`).
- Run one uvicorn process. Multi-process/multi-worker mode is unsupported (in-memory lock/state); SQLite partial unique index is the last line of defence.
- Default bind in docs is `127.0.0.1:8000` (loopback). Binding to a LAN interface exposes unauthenticated camera preview and controls to that network.

## 7. Failure modes and resilience

| Failure | Behaviour |
|---|---|
| Camera missing/unopenable | `503 Camera unavailable`, no session row |
| Camera stops mid-session (live webcam) | 30 consecutive failed reads → session `error`, camera released, preview cleared |
| Video file EOF | Session ends `stopped` |
| Repeated start | `409` with active session id |
| Stop while worker blocked in driver | Bounded join/release; `500` rather than hanging |
| Database slow | Snapshot queue drops samples (logged) instead of blocking CV/WS |
| Unclean shutdown | Active sessions marked `stopped` on next startup |
| AI provider key missing | Backend still serves monitoring/analytics; insight POST `503` (generic message, no provider/model name) |
| AI provider HTTP/network/timeout/invalid JSON | `502` generic message; server logs detail; nothing persisted |
| Frontend backend unreachable | Dashboard error states with retry; CORS origin must match backend allow-list |

## 8. Scaling and non-functional characteristics

- Measured CPU throughput: roughly 5–8 FPS on this machine (AMD Ryzen 5 7520U, CPU-only PyTorch), degrading with more people in frame. Not real-time on many-person classroom footage.
- One camera, one active session, one uvicorn process, one browser user assumption.
- No authentication, authorisation, TLS, rate limiting, or multi-tenant isolation — local demo scope only.
- SQLite file unencrypted at rest; retains session metadata and aggregate snapshots until manually deleted.

## 9. Out of scope (MVP)

Authentication/multi-user, school/classroom management, student database, facial/emotion recognition, attendance identification, individual tracking profiles, RTSP/CCTV, Raspberry Pi/IoT, cloud video storage, mobile app, custom model training, appearance re-identification, multi-school analytics.

## 10. Related documents

- `PRD.md` — product requirements
- `docs/phase2-backend.md` — API, WebSocket, DB, analytics, webcam evidence
- `docs/phase3-frontend.md` — dashboard, data flow, browser validation
- `docs/phase4-insights.md` — AI insight design, provider configuration, grounding, validation
- `docs/privacy-security-audit.md` — privacy and security audit
- `docs/phase5-final-verification.md` — final verification, limitations, readiness
- `docs/hackathon-submission.md` — submission checklist and demo plan
