# Smart Attend — AI-Powered Classroom Activity Analyzer

**Tagline:** *Beyond Attendance, Towards Classroom Intelligence.*

**Status:** Local hackathon MVP (Phase 1–4 implemented, Phase 5 verification/documentation complete).

**License:** Project license not yet declared; Ultralytics/YOLO11n-pose dependency is AGPL-3.0 — see [License information](#license-information).

## Overview

Smart Attend is a local web application that turns a webcam or video feed into classroom activity observations for teachers. It detects people with a pretrained pose model, classifies posture/movement into `sitting`, `standing`, `moving`, or `unknown`, aggregates counts into 5-second snapshots, and presents live monitoring, analytics, session history, and optional AI-generated classroom insights on a dashboard.

The MVP is built around **phase-by-phase vertical slices**:

| Phase | Delivered |
|---|---|
| Phase 1 | Local Python CV pipeline (OpenCV + YOLO11n Pose + posture/motion classification + temporal smoothing) |
| Phase 2 | FastAPI backend around the pipeline: one active session, REST controls/analytics, WebSocket detection updates, in-memory preview endpoint, SQLite persistence |
| Phase 3 | Next.js dashboard: live monitoring, preview overlays, analytics charts, session history |
| Phase 4 | Grounded AI insights via an OpenRouter-compatible provider (free router by default) from aggregate metrics only, with data-quality gating, validated JSON, persistence, and dashboard panel |
| Phase 5 | Final verification, privacy/security audit, architecture docs, hackathon preparation |

**What Smart Attend is not:** it is not an attendance system, does not identify students, performs no facial/emotion recognition, does not score attention or learning quality, and does not make automatic decisions about students. All labels describe estimated body posture and movement only, and AI output is advisory for teacher review.

## Problem statement

Teachers need to notice changes in classroom activity during a lesson, but those dynamics are hard to observe consistently and document over time. Traditional attendance information does not describe what is happening in the room. Teachers need an additional, low-friction signal that highlights activity patterns and asks them whether the situation warrants a closer look — without turning the classroom into a surveillance or student-scoring system.

## Product vision

Help teachers understand classroom activity dynamics through privacy-conscious computer vision and actionable, grounded insights — as a decision-support aid that complements, never replaces, teacher judgement.

## Core features

1. **Live camera monitoring** — start/stop a single monitoring session from the dashboard; live JPEG preview with bounding-box overlays, connection/status indicators, and clear error states. The camera is opened by the local backend (webcam index or video file path).
2. **Computer vision activity detection** — YOLO11n-pose returns person boxes and 17 COCO keypoints; a rule-based classifier estimates sitting/standing, a tracker with motion compensation estimates moving, temporal smoothing stabilises labels, and insufficient evidence produces `unknown`.
3. **Classroom activity analytics** — SQLite stores only 5-second aggregate counts; the dashboard shows summary metrics, activity distribution, activity trend, session history, and empty states. No placeholder or fabricated data.
4. **AI classroom insights** — deterministic data-quality gating blocks sessions with insufficient data; the configured AI provider (OpenRouter-compatible chat completions; default model `openrouter/free`) receives aggregate metrics only (never frames/keypoints/boxes/track IDs) and returns a JSON-validated title, summary, observed pattern, recommendation, severity, and evidence. Insights are generated only on explicit request and stored per session (regeneration replaces). Provider/model details are kept server-side and are not shown in the dashboard or API response.

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Teacher browser"]
        UI["Next.js dashboard<br/>localhost:3000 or :3001"]
    end

    subgraph Backend["FastAPI backend (:8000, local)"]
        API["REST API /api/*"]
        WS["WebSocket /ws/monitoring<br/>detection updates only"]
        MS["MonitoringService<br/>one active session"]
        CV["CV worker thread<br/>OpenCV → YOLO11n-pose → posture/motion → smoother"]
        SW["SnapshotWriter thread"]
        INS["InsightService<br/>quality gate + prompt + validation"]
    end

    DB[("SQLite<br/>monitoring_sessions<br/>activity_snapshots<br/>session_insights")]
    CAM["Webcam or video file<br/>(backend machine)"]
    AIAPI["OpenRouter-compatible AI API<br/>aggregate metrics only"]

    CAM --> CV
    MS --> CV
    CV -- "latest frame in memory" --> API
    CV -- "detection_update payload" --> WS
    CV -- "5s aggregate snapshot" --> SW
    SW --> DB
    MS --> DB
    UI -- "REST: start/stop/analytics/insights/preview" --> API
    UI <-- "WebSocket" --> WS
    API --> INS
    INS --> DB
    INS -- "HTTPS, explicit user request" --> AIAPI
```

**Implementation note vs PRD sketch:** the PRD sketched a browser camera client; the implemented MVP opens the camera/video **on the backend machine** and exposes a read-only polled JPEG preview endpoint. Frames never travel browser → backend and are never persisted; WebSocket payloads contain only derived detections (`track_id`, `activity`, `confidence`, `bbox`). Full details: [`docs/architecture.md`](docs/architecture.md).

### CV pipeline

```
frame → YOLO11n-pose (boxes + 17 keypoints) → PoseEstimator (normalize/validate)
      → ActivityClassifier (sitting / standing / unknown)
      → CameraMotionEstimator (background optical flow, pan compensation)
      → TemporalSmoother (tracking, compensated speed, confidence-weighted vote)
      → WebSocket detection payload + dashboard overlay / optional OpenCV window
```

- **Multiple people:** all person boxes above the confidence threshold are processed; each gets a temporary session-local track ID.
- **Smoothing:** confidence-weighted majority vote per track over a time window, with minimum observation duration/count before emitting a label.
- **Moving:** bbox-center speed in body heights per second minus estimated camera translation; hysteresis enter/exit thresholds; constant-velocity prediction bridges short occlusions.
- **Unknown:** incomplete/low-confidence keypoints, non-upright torso, missing leg chain, close sitting/standing scores, or calibrated confidence below threshold.

## Tech stack

| Layer | Technology | Version (measured) | License |
|---|---|---|---|
| Backend | Python | 3.12.10 | PSF |
| Backend | FastAPI | 0.141.1 | MIT |
| Backend | Uvicorn | 0.49.0 | BSD-3-Clause |
| Backend | Pydantic | 2.13.4 | MIT |
| Backend | websockets | 16.1.1 | BSD-3-Clause |
| Backend AI | OpenRouter-compatible Chat Completions API (stdlib `urllib`) | endpoint `https://openrouter.ai/api/v1`; default model `openrouter/free` | Provider terms apply |
| CV | OpenCV (`opencv-python`) | 5.1.0.95 | Apache-2.0 |
| CV | Ultralytics | 8.4.262 | **AGPL-3.0** |
| CV model | YOLO11n Pose (`yolo11n-pose.pt`) | 2,874,462 params, 6.26 MB, 17 COCO keypoints | **AGPL-3.0** |
| ML runtime | PyTorch CPU build | 2.16.0+cpu (no CUDA) | BSD-3-Clause |
| Persistence | SQLite (Python `sqlite3`) | stdlib | Public domain |
| Frontend | Next.js (App Router, JavaScript) | 16.5.3 | MIT |
| Frontend | React / React DOM | 19.3.1 | MIT |
| Frontend | Tailwind CSS | 4.3.3 | MIT |
| Frontend | shadcn/ui + Radix UI | shadcn 4.24.1 / radix-ui 1.10.1 | MIT |
| Frontend | Recharts | 3.11.3 | MIT |
| Frontend | Lucide React | 1.96.0 | ISC |
| Frontend | class-variance-authority | 0.7.1 | Apache-2.0 |
| Frontend | cn | 0.5.2 | MIT |
| Tooling | Node.js / npm | 24.13.1 / 11.8.0 | MIT / Artistic-2.0 |
| Testing | pytest / httpx | 9.1.1 / 0.28.1 | MIT / BSD-3-Clause |

Model source: `https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n-pose.pt` (auto-downloaded by Ultralytics; stored at `services/vision/models/yolo11n-pose.pt`, excluded from Git).

Measured environment (2026-12-27): Windows 11 Home Single Language; AMD Ryzen 5 7520U (4 cores / 8 logical processors); 16 GB RAM; AMD Radeon integrated GPU (no CUDA); `USB2.0 HD UVC WebCam` working at index 0 (640×480).

## Repository layout

```
smart-attend/
├── README.md                         # Final project README (this file)
├── PRD.md                            # Product requirements source
├── .env.example                      # Backend env template (empty key placeholder)
├── services/vision/
│   ├── app/
│   │   ├── config.py                 # Env-configurable CV/threshold settings
│   │   ├── main.py                   # Phase 1 CLI loop + FrameProcessor
│   │   ├── core/                     # detector, pose, classifier, motion, smoother
│   │   ├── api/                      # FastAPI app, REST routes, WebSocket, schemas
│   │   ├── analytics/                # snapshot/summary aggregation
│   │   ├── database/                 # SQLite schema and repository
│   │   └── services/                 # monitoring lifecycle, WS hub, insight service
│   ├── scripts/verify_webcam_integration.py
│   ├── tests/                        # Phase 1 + backend + insights tests
│   ├── data/                         # local SQLite files (ignored)
│   ├── models/                       # weights (ignored; download separately)
│   ├── requirements.txt
│   └── requirements-dev.txt
├── docs/
│   ├── architecture.md               # System architecture
│   ├── privacy-security-audit.md     # Privacy and security audit
│   ├── phase5-final-verification.md  # Final verification, limitations, readiness
│   ├── hackathon-submission.md       # Submission checklist and demo plan
│   ├── phase2-backend.md             # Phase 2 API/schema/analytics/evidence
│   ├── phase2-webcam-evidence.json   # Real webcam verification output
│   ├── phase3-frontend.md            # Dashboard data flow and validation
│   └── phase4-insights.md            # AI insight design and validation
└── frontend/                         # Next.js dashboard
    ├── src/app/                      # App Router page/layout
    ├── src/components/dashboard/     # Monitoring, analytics, history, insights
    ├── src/hooks/                    # Data/socket/preview/insight hooks
    ├── src/lib/                      # API client, constants, formatting
    ├── .env.example                  # NEXT_PUBLIC_BACKEND_URL template
    └── package.json
```

## Installation

Prerequisites:

- Python 3.12 (tested with 3.12.10) with ability to install binary wheels (OpenCV, PyTorch CPU, Ultralytics).
- Node.js 24 / npm 11 (tested with 24.13.1 / 11.8.0).
- A webcam visible to the backend machine, or a local video file.
- Internet access for first model download and for optional AI insight generation (OpenRouter-compatible provider).

### 1. Backend dependencies

```powershell
cd services\vision
python -m pip install -r requirements.txt
```

For tests, also install dev dependencies:

```powershell
python -m pip install -r requirements-dev.txt
```

### 2. Model weights

The default path is `services/vision/models/yolo11n-pose.pt`. Ultralytics auto-downloads it when missing if network is available. Otherwise download it from the URL above into `services/vision/models/`, or set `SMART_ATTEND_MODEL_PATH` to an existing file. Weights are not committed (`.gitignore` excludes `services/vision/models/*.pt`).

### 3. Frontend dependencies

```powershell
cd frontend
npm install
```

## Environment configuration

The backend reads process environment variables; it does **not** auto-load `.env` files. `.env.example` at the repository root documents the main backend variables. Export values in your shell (PowerShell `$env:NAME = "value"`), or use a process manager.

### Backend variables

| Variable | Default | Purpose |
|---|---|---|
| `SMART_ATTEND_DATABASE_PATH` | `services/vision/data/smart_attend.db` | SQLite file; relative paths resolve from `services/vision`; `:memory:` is rejected |
| `SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS` | `5` | Aggregate snapshot interval; must be > 0 |
| `SMART_ATTEND_CAMERA_INDEX` | `0` | Default webcam index when start request omits `camera_source` |
| `SMART_ATTEND_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001` | Comma-separated browser origins; methods `GET, POST, OPTIONS`; exposes `X-Preview-Timestamp` |
| `SMART_ATTEND_OPENROUTER_API_KEY` | unset | OpenRouter API key (fallback: `OPENROUTER_API_KEY`); keep on backend only |
| `SMART_ATTEND_OPENROUTER_MODEL` | `openrouter/free` | Model identifier used server-side only; not returned to the browser/UI |
| `SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS` | `60` | Request timeout; must be positive |
| `SMART_ATTEND_OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter-compatible API base URL |
| `SMART_ATTEND_MODEL_PATH` | `models/yolo11n-pose.pt` | Model weights path (relative to `services/vision` or absolute) |
| `SMART_ATTEND_DEVICE` | `cpu` | Ultralytics device (`cpu`, or `0` if CUDA is available) |
| `SMART_ATTEND_IMAGE_SIZE` | `512` | Inference resize size |
| `SMART_ATTEND_DETECTION_CONFIDENCE` | `0.35` | Person detection confidence threshold |
| `SMART_ATTEND_IOU_THRESHOLD` | `0.45` | NMS IoU threshold |
| `SMART_ATTEND_KEYPOINT_CONFIDENCE` | `0.30` | Per-keypoint visibility threshold |
| `SMART_ATTEND_MIN_VISIBLE_KEYPOINTS` | `5` | Minimum visible keypoints for usable pose |
| `SMART_ATTEND_SITTING_KNEE_ANGLE` | `130` | Knee angle (deg) at/below which a leg reads as bent |
| `SMART_ATTEND_STANDING_KNEE_ANGLE` | `150` | Knee angle (deg) at/above which a leg reads as extended |
| `SMART_ATTEND_SITTING_THIGH_DOWN_RATIO` | `0.45` | Hip-to-knee downward ratio for horizontal thigh |
| `SMART_ATTEND_STANDING_THIGH_DOWN_RATIO` | `0.60` | Hip-to-knee downward ratio for vertical thigh |
| `SMART_ATTEND_STANDING_SHIN_DOWN_RATIO` | `0.50` | Knee-to-ankle downward ratio for standing evidence |
| `SMART_ATTEND_MIN_TORSO_VERTICAL_RATIO` | `0.50` | Minimum downward torso alignment (rejects lying/inverted) |
| `SMART_ATTEND_MIN_TORSO_PIXELS` | `8.0` | Minimum torso/limb length in pixels |
| `SMART_ATTEND_MIN_ACTIVITY_CONFIDENCE` | `0.55` | Minimum posture score to emit sitting/standing |
| `SMART_ATTEND_MIN_ACTIVITY_MARGIN` | `0.15` | Minimum gap between sitting and standing scores |
| `SMART_ATTEND_TRACK_IOU_THRESHOLD` | `0.30` | Minimum IoU to keep a track ID across frames |
| `SMART_ATTEND_TRACK_MAX_AGE_SECONDS` | `1.20` | Time before a lost track is discarded |
| `SMART_ATTEND_CAMERA_MOTION_COMPENSATION` | `true` | Enable background optical-flow pan compensation |
| `SMART_ATTEND_MOVING_SPEED_THRESHOLD` | `0.60` | Speed threshold in body heights per second |
| `SMART_ATTEND_MOVING_EXIT_RATIO` | `0.50` | Hysteresis exit ratio |
| `SMART_ATTEND_MOVING_ENTER_OBSERVATIONS` | `2` | Consecutive fast updates to confirm `moving` |
| `SMART_ATTEND_SPEED_SMOOTHING_ALPHA` | `0.50` | EMA smoothing factor for speed |
| `SMART_ATTEND_SMOOTHING_WINDOW` | `30` | Maximum observations kept per track for voting |
| `SMART_ATTEND_SMOOTHING_WINDOW_SECONDS` | `1.0` | Maximum age of observations used in voting |
| `SMART_ATTEND_SMOOTHING_MIN_OBSERVATIONS` | `2` | Minimum recent observations before emitting a label |
| `SMART_ATTEND_SMOOTHING_MIN_OBSERVATION_SECONDS` | `0.40` | Observation duration before emitting a label |

### Frontend variable

| Variable | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_BACKEND_URL` | `http://127.0.0.1:8000` | Backend base URL; WebSocket and preview URLs are derived automatically |

Copy `frontend/.env.example` to `frontend/.env.local` if you need to override it. Never place an AI provider/API key in the frontend.

## Running the project

### Backend setup and run

From `services/vision`:

```powershell
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

- API base: `http://127.0.0.1:8000/api`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/health`
- WebSocket: `ws://127.0.0.1:8000/ws/monitoring`

Run a **single uvicorn worker**. One active session is enforced by in-memory state plus a SQLite partial unique index.

Optional OpenRouter key before starting uvicorn:

```powershell
$env:SMART_ATTEND_OPENROUTER_API_KEY = "your-openrouter-api-key"
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

Without a key, monitoring/analytics still work; insight generation returns `503` with a generic setup hint (no provider/model name is shown in the UI). Free OpenRouter models may have rate limits and data-use terms; check the provider's settings/terms before use.

Quick REST examples:

```powershell
curl.exe http://127.0.0.1:8000/api/health
curl.exe -X POST http://127.0.0.1:8000/api/sessions/start -H "Content-Type: application/json" -d '{"camera_source": 0}'
curl.exe http://127.0.0.1:8000/api/sessions/current
curl.exe -X POST http://127.0.0.1:8000/api/sessions/stop
curl.exe http://127.0.0.1:8000/api/sessions
curl.exe http://127.0.0.1:8000/api/sessions/{session_id}/analytics
curl.exe http://127.0.0.1:8000/api/sessions/{session_id}/insights
curl.exe -X POST http://127.0.0.1:8000/api/sessions/{session_id}/insights
```

Start with a video file instead of a webcam: `{"camera_source": "path\\to\\clip.mp4"}`. See [`docs/phase2-backend.md`](docs/phase2-backend.md) for the full API, WebSocket payload, DB schema, analytics definitions, and evidence.

### Frontend setup and run

From `frontend`:

```powershell
npm install
npm run dev
```

Open `http://localhost:3000`. If port 3000 is already in use (for example by another local service), Next.js may use 3001 automatically or you can run:

```powershell
npm run dev -- -p 3001
```

Backend CORS allows both `localhost`/`127.0.0.1` on ports 3000 and 3001 by default; set `SMART_ATTEND_CORS_ORIGINS` if you use another origin. Production build:

```powershell
npm run build
npm run start
```

### Phase 1 standalone CV demo (optional)

From `services/vision`:

```powershell
python -m app.main                 # webcam index 0 with OpenCV window
python -m app.main --source path\to\clip.mp4
python -m app.main --max-frames 100 --no-display
```

Press `q` or `Esc` in the OpenCV window to stop and release the camera.

## Demo flow (5–7 minutes)

Full checklist and fallbacks: [`docs/hackathon-submission.md`](docs/hackathon-submission.md).

1. Start backend (`127.0.0.1:8000`) with `SMART_ATTEND_OPENROUTER_API_KEY` set; start frontend (`localhost:3000` or `:3001`).
2. Open the dashboard; confirm backend online and WebSocket connected.
3. Click **Start** → show live preview with bounding-box overlay, live people/activity counts, and status.
4. Let the session run at least 15–20 seconds (to collect multiple 5-second snapshots); click **Stop**.
5. Show session history, analytics summary, activity distribution donut, activity trend chart; select the finished session.
6. Click **Generate insight** in the AI classroom insights panel; show data-quality badge, summary, observed pattern, recommendation, severity, evidence, and the teacher-review disclaimer.
7. Explain privacy design, grounded AI constraints, measured evidence (72 tests, lint/build, real webcam run), and honest limitations.

## Testing evidence

### Automated checks (run 2026-12-27 in this repository)

| Check | Command | Result |
|---|---|---|
| Backend tests | `python -m pytest -q` (from `services/vision`) | **72 passed** in 19.31s |
| Frontend lint | `npm run lint` (from `frontend`) | Clean, no warnings/errors |
| Frontend production build | `npm run build` (from `frontend`) | Success (Next.js 16.5.3; compiled, 4/4 static pages generated) |

Test breakdown:

- **29 Phase 1 tests:** detector/pose/classification/motion/smoothing/CLI behaviour.
- **25 Phase 2 backend tests:** health, app factory/env, start/stop single pipeline, CORS (3000 + 3001), preview endpoint, duplicate start `409`, unavailable camera `503`, camera failure mid-session, WebSocket payload/reconnect/cleanup, SQLite persistence + analytics, history pagination, graceful shutdown, bounded camera release.
- **18 Phase 4 insight tests:** unknown session `404`, insufficient data `422`, zero observations, grounded prompt + validated persistence, regeneration replacement, invalid AI response `502` without persistence, provider exception `502`, missing key `503` without provider/model exposure, fenced JSON parsing, env config, deterministic quality levels, OpenRouter request construction via mocked `urlopen` (Bearer auth, hidden attribution, prompt contents, model stored internally but omitted from API response), HTTP error `502`, invalid payload `502`.
- Backend tests run end-to-end through FastAPI's `TestClient` using fake camera/processor, fake insight-generator fixtures, and a mocked OpenRouter HTTP transport. No live provider call is included.

### Real webcam integration evidence (Phase 2)

Script: `services/vision/scripts/verify_webcam_integration.py`; output saved in [`docs/phase2-webcam-evidence.json`](docs/phase2-webcam-evidence.json).

Reproduce:

```powershell
cd services\vision
python scripts\verify_webcam_integration.py --duration 11 --output "D:\projects\smart-attend\docs\phase2-webcam-evidence.json"
```

Actual run summary (`2026-12-27T05:23:33Z`):

| Check | Actual result |
|---|---|
| Health before start | `200`, `status: ok`, `database: ok`, `active_session: false` |
| Start webcam index 0 | `201`, session `b16dd887-4152-4ac7-a46f-4c1a738196f5`, status `active` |
| WebSocket updates | 67 `detection_update` payloads in ~11 s; `people_count` 1 |
| Payload content | `track_id: 1`, `activity: "unknown"`, `confidence: 0.0`, bbox ~`[11, 138, 627, 480]` |
| Stop | `200`, status `stopped`, ended `2026-12-27T05:23:55.366Z`; no active session after |
| History / snapshots | 1 session; 2 snapshot rows, 1 person each |
| Analytics | `snapshot_count: 2`, `total_person_observations: 2`, `average_people_count: 1.0`, `duration_seconds: 11.448`, `unknown: 2` (100%) |
| Raw frames stored | `false` |
| Server shutdown | `Application shutdown complete` |

The person was visible only as an upper-body close-up at the frame edge, so posture was withheld as `unknown` (intended conservative behaviour). The scene is uncontrolled; this demonstrates integration, not accuracy. An earlier run with nobody in frame produced `people_count: 0`, 83 updates, 2 zero-observation snapshots.

### Browser E2E (Phase 3, documented)

From [`docs/phase3-frontend.md`](docs/phase3-frontend.md): all four dashboard sections rendered; backend online and WebSocket connected states appeared; an active session showed a preview image, four detection overlays, live activity counts, two Recharts surfaces, and history rows; stop removed preview and returned to idle; analytics session filter switched sessions. The test used a real Phase 1 video fixture as the session source; the browser did not open its own camera.

### Live AI provider validation status

The insight backend now calls an OpenRouter-compatible Chat Completions endpoint using Python's standard library `urllib` (Bearer auth, timeout, `X-OpenRouter-App-Visibility: hidden`), with the model defaulting to `openrouter/free`. The provider/model name is stored in the internal SQLite row for audit, but is intentionally **not returned by the API response and not shown in the dashboard**; API error messages are generic. Automated tests cover request construction/headers, response parsing, prompt grounding, validation, persistence, and error mapping using an injected fake generator or a mocked `urlopen`; no live provider call is included.

**Live OpenRouter generation through the backend API was verified on 2026-12-27** with the project owner's real key (session `6410dbd6-40a0-4a7b-8560-4e3a8af061f7`): generation returned `200` in ~32 s, a schema-valid grounded insight was persisted, and the response contained no `model`/provider wording (model stored only in SQLite). The first live attempt exposed a real free-router failure (`finish_reason='length'`, empty content because reasoning consumed `max_tokens=1024`); the request now uses `max_tokens=4096`, `reasoning: {"effort": "minimal"}`, and a 60 s timeout. **Dashboard click-through with a live response was not re-run by the agent** (API-level live validation only); capture a sanitized browser run during rehearsal. See [`docs/phase4-insights.md`](docs/phase4-insights.md) and [`docs/phase5-final-verification.md`](docs/phase5-final-verification.md).

## Measured verification results (2026-12-27, this machine)

Benchmarks were run on CPU only (`torch.cuda.is_available() == False`) with `image_size=512`. Evaluation fixtures were generated outside the repository from real COCO8-pose images and Ultralytics `bus.jpg` crops because no controlled multi-person physical scene was available. "Before" tracking/panning rows were re-measured with the previous tracker implementation on the same final fixtures.

### Frame rate (30 frames per clip, wall clock)

| Scenario | Before (FPS) | After (FPS) | Inference after (ms/frame) | Max people detected |
|---|---|---|---|---|
| `people_2` (2-person still, real image) | 9.75 | 7.37 | 112.5 | 2 |
| `people_3` (3-person still, real image) | 8.07 | 7.53 | 118.0 | 3 |
| `people_4` (4-person still, real image) | 7.85 | 5.17 | 146.2 | 4 |
| `people_5` (5-person still, real image) | 7.89 | 6.52 | 113.8 | 5 |
| Live webcam index 0 (640×480) | 6.69 | 6.40 | 116.4 | 1–2 (uncontrolled) |

Repeat run: 7.53 / 6.32 / 5.95 / 5.97 / 6.11 FPS; throughput varies roughly **5–8 FPS** with CPU load. Inference dominates (~112–146 ms/frame). **No FPS improvement is claimed**; real-time optimization remains future work, and the 4-person case can dip near/below the PRD 5–10 FPS lower bound. These numbers are hardware-specific and not a claim about many-person classroom footage.

### Detection labels (30-frame static clips, summed over frames)

Before/after labels were identical: `people_2` 52 standing + 8 unknown; `people_3` 52 sitting + 26 standing + 12 unknown; `people_5` 26 sitting + 78 standing + 46 unknown; `people_4` 104 standing + 16 unknown. Detected max people stayed 2/3/4/5; `moving` stayed 0.

Live webcam notes: a close-up run produced 30 `unknown` + 0 `moving` (no legs visible ⇒ posture correctly withheld, panning false positive gone at 6.11 FPS). A later uncontrolled live rerun showed 2 detections and 15 `moving` + 21 `unknown`; not used to claim deterministic improvement.

### Tracking and camera panning (deterministic fixtures)

| Test | Before | After |
|---|---|---|
| Camera pan, moving labels post-warmup | 22 / 162 (13.6%) | **0 / 162 (0%)** |
| Static camera control, moving labels | 0 / 150 | 0 / 150 |
| Crossing, person A ID changes (visible frames) | 1 (IDs 2→3) | **0 (stays ID 2)** |
| Crossing, person B ID changes | 0 | 0 |
| Close together with small jitter, both people | 0 ID changes, 0 missing | 0 ID changes, 0 missing |
| Occlusion behind a pillar, person A ID changes | 1 | **1 (still unresolved)** |
| Occlusion visible-frame misses | 9 | 9 |

In the crossing fixture person A is hidden behind B for 12 frames; frames where A is covered are excluded. Velocity prediction retains ID 2 on reappearance. Pillar occlusion still loses the ID because re-emerging detections are clipped slivers (partial bbox), so IoU re-association fails; appearance re-identification is not implemented.

Other checks: `bus.jpg` finds 4 people; COCO `000000000077.jpg` finds 3 (2 sitting, 1 standing); COCO `000000000049.jpg` finds 3 sitting; full pipeline renders boxes/skeletons at ~121–163 ms at `image_size` 480–640 CPU. Fixtures are verification-only and stored outside the repository.

## Known limitations and honest notes

- **Occlusion ID recovery is poor:** a person clipped by an occluder/desk loses their track ID on reappearance (measured 1 switch). Only short full-body occlusions are bridged by velocity prediction. No appearance/face re-identification.
- **Panning compensation is translation-only:** background optical flow needs enough static texture; zoom, rotation, low-texture/dark scenes, or moving-person-dominated frames can defeat it or cause `moving` errors. It adds CPU overhead.
- **Live webcam conditions varied:** no physical multi-person scene was available; multi-person counts, panning, crossing, and occlusion were evaluated on real-image-based composite fixtures. Close-up bodies yield `unknown` by design.
- **Posture is a geometric heuristic:** desk occlusion, partial bodies, unusual angles, crouching/kneeling produce `unknown` or misclassification. It does not determine attention, emotion, or intent, and must not be used as attendance/learning-quality evidence.
- **`moving` can be triggered by upper-body motion** even if a person stays in place; extreme camera motion outside optical-flow assumptions can create false movement.
- Labels for nearby people can overlap in the Phase 1 OpenCV overlay.
- **CPU-only performance:** roughly 5–8 FPS at default `image_size=512`; the 4-person measured case reached ~5.2 FPS, at the lower edge of the PRD target.
- **Model weights are not committed:** `*.pt` is ignored; weights must be fetched separately (auto-download or manual). The repository is a Git repository.
- **No authentication/multi-user, TLS, CSRF protection, rate limiting, or retention UI:** local loopback demo only. Running multiple uvicorn workers is unsupported. If bound to a LAN interface, unauthenticated preview, controls, analytics, and path-based camera source become reachable.
- **SQLite is unencrypted:** stores session metadata (including `camera_source` string), 5-second aggregate counts, and AI note text until manually deleted; no delete/retention endpoint exists. Snapshots can be dropped under slow SQLite by design; no partial snapshot on stop.
- **Analytics are per-snapshot observations:** `total_person_observations` sums per-snapshot counts and is not a unique-person count. Sessions shorter than the snapshot interval have zero snapshots.
- **Camera source is backend-side:** the browser does not open its own camera; preview is a polled JPEG from the backend machine. `/ws/monitoring` is latest-only and sends no frames; `camera_source` accepts a local file path (fine locally, restrict before remote use).
- **AI insights scope:** one stored insight per session (regeneration replaces it), generated only on explicit request; requires backend key + network. Schema validation ensures structure, not perfect semantic grounding; teacher review is required, and the UI states the output is advisory and not attention/emotion/learning-quality judgement.
- **Licensing:** Ultralytics and YOLO11n-pose are AGPL-3.0; review obligations before distributing or hosting publicly; there is no project `LICENSE` file yet.
- **Shared global Python environment:** `pip check` reports conflicts in unrelated packages (databricks-sdk/mlflow/selenium) on this machine; use an isolated venv for reproducible installs.

## Privacy and security considerations

Full audit: [`docs/privacy-security-audit.md`](docs/privacy-security-audit.md).

- **No raw video/frames persisted:** frames are processed in memory; the preview buffer holds only the latest frame and is cleared on stop; no `imwrite`/`VideoWriter`.
- **No identity/emotion inference:** no face recognition, emotion detection, student profiles, or attendance identification. Track IDs are temporary, session-local, and not stored.
- **Minimal storage:** SQLite stores session metadata, 5-second aggregate counts, and AI note text only. No keypoints, boxes, track IDs, or images are stored.
- **Grounded AI egress:** only aggregate metrics, duration/timestamps, quality info, and up to 120 recent time-series points go to the configured AI provider (OpenRouter and its routed model provider), only on explicit user request. No frames, keypoints, boxes, track IDs, or API keys are sent to the model prompt. Prompt rules forbid inventing data, inferring attention/emotion/intent, and identifying students. Model/provider details are not exposed in the UI or API response.
- **Secrets:** API key stays in backend environment variables, never in the frontend, DB, or logs; `.env`/`.env*` are ignored; only `.env.example` with empty key is tracked; no secrets or databases/models tracked in Git.
- **Input/output handling:** React escapes rendered text; no `dangerouslySetInnerHTML`; SQL uses bound parameters; insight output is schema-validated and provider errors return generic `502` messages.
- **Operational guardrails for the demo:** bind backend to `127.0.0.1`; do not expose port 8000 publicly; keep the CORS allow-list explicit; stop monitoring when done; delete `services/vision/data/` after the demo if records are not needed. No auth/TLS/rate limiting/retention UI exists — a third-party AI provider notice/consent flow is not implemented and must be handled by the operator. Free OpenRouter models can have rate limits and data-use/training policies; review provider settings/terms before sending real classroom metrics.

## License information

- **Ultralytics package and YOLO11n-pose weights:** AGPL-3.0. AGPL is a strong network-use copyleft license; review obligations before distributing, modifying, or offering this application over a network, or obtain an appropriate commercial Ultralytics license. Do not assume the model is free for closed-source commercial use.
- **Direct dependencies:** FastAPI MIT, Pydantic MIT, Uvicorn BSD-3-Clause, websockets BSD-3-Clause, OpenCV Apache-2.0, PyTorch BSD-3-Clause, Next.js/React/Tailwind/shadcn/Radix/Recharts/cn MIT, Lucide ISC, class-variance-authority Apache-2.0, pytest MIT, httpx BSD-3-Clause. Transitive dependencies and AI provider terms should be reviewed before distribution.
- **Project code:** no `LICENSE` file is present yet (all rights reserved by default). Decide and add a project license plus third-party notices before publishing or submitting publicly; compatibility with AGPL-3.0 should be reviewed.

## Documentation index

- [`PRD.md`](PRD.md) — product requirements
- [`docs/architecture.md`](docs/architecture.md) — architecture, data flows, API surface, failure modes
- [`docs/privacy-security-audit.md`](docs/privacy-security-audit.md) — privacy and security audit
- [`docs/phase5-final-verification.md`](docs/phase5-final-verification.md) — final verification, remaining issues, readiness assessment
- [`docs/hackathon-submission.md`](docs/hackathon-submission.md) — submission checklist, demo script, fallbacks
- [`docs/phase2-backend.md`](docs/phase2-backend.md) — Phase 2 API/WebSocket/SQLite/analytics/evidence
- [`docs/phase2-webcam-evidence.json`](docs/phase2-webcam-evidence.json) — real webcam evidence output
- [`docs/phase3-frontend.md`](docs/phase3-frontend.md) — dashboard data flow and browser validation
- [`docs/phase4-insights.md`](docs/phase4-insights.md) — AI insights design and validation
