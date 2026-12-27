# Smart Attend — Phase 1/2/3/4 Computer Vision PoC, Backend, Frontend, and AI Insights

This repository contains **Phase 1, Phase 2, Phase 3, and Phase 4**:

- **Phase 1:** a local Python program that opens a webcam (or a video file), detects people with a pretrained YOLO Pose model, draws bounding boxes and pose skeletons, classifies posture, detects movement across frames, and smooths labels over time using OpenCV.
- **Phase 2:** a local FastAPI backend around the same CV pipeline, with one active monitoring session, REST control/analytics endpoints, WebSocket detection updates, and SQLite session/snapshot persistence.
- **Phase 3:** a Next.js dashboard in `frontend/` that consumes the Phase 2 backend, adds a camera preview endpoint integration, CORS support, four monitoring sections, Recharts analytics, session history, and WebSocket reconnect/dedupe handling. See [`docs/phase3-frontend.md`](docs/phase3-frontend.md) for details.
- **Phase 4:** grounded Gemini AI insights generated only from stored aggregate metrics, with deterministic data-quality gating, validated JSON output, SQLite persistence, and a dashboard insight panel. See [`docs/phase4-insights.md`](docs/phase4-insights.md) for details.

Authentication/multi-user, RTSP/CCTV, and deployment infrastructure are not implemented yet (`PRD.md`). Live Gemini generation requires a backend API key (see Phase 4 below).

## Environment audit (measured 2026-12-27)

| Item | Result |
|---|---|
| Python | 3.12.10 (Windows Store Python) |
| OS | Windows 11 Home Single Language |
| CPU | AMD Ryzen 5 7520U, 4 cores / 8 logical processors |
| GPU | AMD Radeon integrated (512 MB reported), no CUDA |
| PyTorch | 2.16.0+cpu, `torch.cuda.is_available()` is `False` |
| RAM | 16 GB |
| Webcam | `USB2.0 HD UVC WebCam` status OK; OpenCV index 0 returns 640×480 frames; index 1 also opens |
| OpenCV | 5.1.0 (opencv-python 5.1.0.95) |
| Ultralytics | 8.4.262 |
| pytest | 9.1.1 |

Model:

- **Model:** Ultralytics YOLO11n Pose (`yolo11n-pose.pt`), 2,874,462 parameters, 6.26 MB, 17 COCO keypoints.
- **Source:** https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n-pose.pt (auto-downloaded by Ultralytics and stored at `services/vision/models/yolo11n-pose.pt`).
- **License:** AGPL-3.0 (Ultralytics package metadata reports `License: AGPL-3.0`; the pretrained weights are distributed by Ultralytics under the same project license). Review AGPL obligations before distributing or hosting this application publicly; do not assume the model is free for closed-source commercial use.
- **Device:** CPU inference. No GPU acceleration is available with the installed CPU-only PyTorch build.

## Project layout

```
services/vision/
├── app/
│   ├── config.py                  # env-configurable thresholds, camera, model path
│   ├── main.py                    # Phase 1 webcam/video loop, OpenCV overlays, FrameProcessor
│   ├── core/                      # Phase 1 detector, pose, classifier, motion, smoother
│   ├── api/                       # Phase 2 FastAPI app, REST routes, WebSocket, schemas
│   ├── analytics/                 # Phase 2 snapshot/summary aggregation
│   ├── database/                  # Phase 2 SQLite schema and repository
│   └── services/                  # Phase 2 lifecycle/WebSocket hub + Phase 4 Gemini insight service
├── scripts/verify_webcam_integration.py  # Phase 2 real-webcam evidence script
├── data/                          # local SQLite files (ignored by git)
├── models/yolo11n-pose.pt
├── tests/
├── pytest.ini
├── requirements.txt
└── requirements-dev.txt

docs/phase2-backend.md             # Phase 2 API, schema, analytics, verification
docs/phase2-webcam-evidence.json   # Actual Phase 2 webcam verification output
docs/phase3-frontend.md           # Phase 3 Next.js dashboard, data flow, validation
docs/phase4-insights.md           # Phase 4 Gemini insights, data quality, API, validation
frontend/                         # Next.js dashboard (JavaScript, Tailwind, shadcn/ui, Recharts)
```

## Setup and run

### Phase 1 CV demo

From `services/vision`:

```powershell
python -m pip install -r requirements.txt
python -m app.main
```

The default model path is `services/vision/models/yolo11n-pose.pt`. If it is missing, either download the file from the URL above into `services/vision/models/`, or set `SMART_ATTEND_MODEL_PATH`. If Ultralytics cannot download it automatically, `app.main` exits with a clear error message.

Useful options:

```powershell
python -m app.main --source 0                 # webcam index 0 (default)
python -m app.main --source path\to\clip.mp4  # video file
python -m app.main --max-frames 100 --no-display  # benchmark without a window
python -m app.main --model path\to\weights.pt
```

Controls: `q` or `Esc` in the OpenCV window stops monitoring and releases the camera. A summary (frames, wall-clock throughput, mean inference time, max people per frame, activity label counts) is printed on exit. Frame or camera errors exit non-zero with a short message instead of a stack trace.

### Phase 2 backend

From `services/vision`:

```powershell
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

Then use the REST API or Swagger UI at `http://127.0.0.1:8000/docs`. Example:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/sessions/start -H "Content-Type: application/json" -d '{"camera_source": 0}'
curl.exe http://127.0.0.1:8000/api/sessions/current
curl.exe -X POST http://127.0.0.1:8000/api/sessions/stop
```

`POST /api/sessions/start` opens the webcam (or a video path) and starts the same Phase 1 pipeline in a worker thread; `POST /api/sessions/stop` stops it. Only one session can be active. Detection updates stream over `ws://127.0.0.1:8000/ws/monitoring`; snapshots are stored in SQLite every 5 seconds. A read-only preview endpoint also exposes the latest in-memory frame of the active session. Backend configuration uses `SMART_ATTEND_DATABASE_PATH`, `SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS`, `SMART_ATTEND_CAMERA_INDEX`, `SMART_ATTEND_CORS_ORIGINS`, and the existing Phase 1 variables; `.env.example` lists the main values (export them in your shell; the app does not auto-load `.env`).

Real-webcam evidence can be regenerated with:

```powershell
python scripts\verify_webcam_integration.py --duration 11 --output "D:\projects\smart-attend\docs\phase2-webcam-evidence.json"
```

Full API, WebSocket, database, analytics, and verification notes are in [`docs/phase2-backend.md`](docs/phase2-backend.md).

### Phase 3 frontend

From `frontend`:

```powershell
npm install
npm run dev
```

The dashboard runs at `http://localhost:3000` by default and uses the backend at `http://127.0.0.1:8000` by default. Set `NEXT_PUBLIC_BACKEND_URL` in `frontend/.env.example` if the backend is on another host. See [`docs/phase3-frontend.md`](docs/phase3-frontend.md).

### Phase 4 AI insights

Set a Gemini API key on the backend before starting it (never in the frontend):

```powershell
$env:SMART_ATTEND_GEMINI_API_KEY = "your-gemini-api-key"
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

Optional: `SMART_ATTEND_GEMINI_MODEL` (default `gemini-2.5-flash`) and `SMART_ATTEND_GEMINI_TIMEOUT_SECONDS` (default `30`). `GEMINI_API_KEY` is accepted as a fallback. Without a key the backend still runs; insight generation returns `503` with a setup hint.

Endpoints:

```powershell
curl.exe http://127.0.0.1:8000/api/sessions/{session_id}/insights
curl.exe -X POST http://127.0.0.1:8000/api/sessions/{session_id}/insights
```

An insight is generated only when the session has at least 2 stored snapshots, at least 1 person observation, and at least 5 seconds of duration; otherwise `POST` returns `422`. Deterministic data quality (`insufficient`/`low`/`medium`/`high`), the grounding prompt rules, validated output schema, persistence (`session_insights` table), and error responses are documented in [`docs/phase4-insights.md`](docs/phase4-insights.md). The dashboard's **AI classroom insights** panel lets the teacher generate/regenerate an insight for the selected session and displays quality, severity, summary, observed pattern, recommendation, and evidence.

## Pipeline

```
frame -> YOLO11n-pose (boxes + 17 keypoints) -> PoseEstimator (normalize/validate)
      -> ActivityClassifier (posture: sitting/standing/unknown)
      -> CameraMotionEstimator (background optical flow, pan/tilt only)
      -> TemporalSmoother (IoU + velocity tracking, compensated movement, time-window vote)
      -> OpenCV overlay (boxes, skeleton, label, detection count)
```

- **Multiple people:** all person boxes passing the confidence threshold are processed; each gets a temporary session-local track ID.
- **Detection output:** bounding box, detection confidence, keypoints, activity label, activity confidence, temporary track ID.
- **Temporal smoothing:** confidence-weighted majority vote per track over a time window (`smoothing_window_seconds`) capped by `smoothing_window` observations, with a minimum observation duration and minimum observation count before a label is emitted (earlier frames show `unknown`). This makes vote behavior less dependent on frame rate. Posture labels are not evidence of attention, emotion, or understanding.
- **Moving:** estimated from normalized bbox-center speed (body heights per second) minus estimated camera translation. It requires `moving_enter_observations` consecutive fast updates to turn on and stays on until speed drops below `moving_speed_threshold * moving_exit_ratio` (hysteresis). Constant-velocity prediction (reach capped at 0.5 s) re-associates short occlusions; stale tracks are never matched by unbounded extrapolation.
- **Unknown:** returned when keypoints are incomplete/low-confidence, the torso is not upright, a full leg chain is unavailable, sitting/standing scores are too close, or the calibrated confidence is below threshold. Confidence is scaled down for poses close to the sitting/standing decision margin.

### Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `SMART_ATTEND_CAMERA_INDEX` | `0` | Default webcam index |
| `SMART_ATTEND_MODEL_PATH` | `models/yolo11n-pose.pt` | Model weights path (relative to `services/vision` or absolute) |
| `SMART_ATTEND_DEVICE` | `cpu` | Ultralytics device (`cpu`, or `0` if CUDA is available) |
| `SMART_ATTEND_IMAGE_SIZE` | `512` | Inference resize size |
| `SMART_ATTEND_DETECTION_CONFIDENCE` | `0.35` | Person detection confidence threshold |
| `SMART_ATTEND_IOU_THRESHOLD` | `0.45` | NMS IoU threshold |
| `SMART_ATTEND_KEYPOINT_CONFIDENCE` | `0.30` | Per-keypoint visibility threshold |
| `SMART_ATTEND_MIN_VISIBLE_KEYPOINTS` | `5` | Minimum visible keypoints for a usable pose |
| `SMART_ATTEND_SITTING_KNEE_ANGLE` | `130` | Knee angle (degrees) at/below which a leg reads as bent |
| `SMART_ATTEND_STANDING_KNEE_ANGLE` | `150` | Knee angle (degrees) at/above which a leg reads as extended |
| `SMART_ATTEND_SITTING_THIGH_DOWN_RATIO` | `0.45` | Hip-to-knee downward ratio at/below which a thigh reads as horizontal |
| `SMART_ATTEND_STANDING_THIGH_DOWN_RATIO` | `0.60` | Hip-to-knee downward ratio at/above which a thigh reads as vertical |
| `SMART_ATTEND_STANDING_SHIN_DOWN_RATIO` | `0.50` | Knee-to-ankle downward ratio for full standing evidence |
| `SMART_ATTEND_MIN_TORSO_VERTICAL_RATIO` | `0.50` | Minimum downward torso alignment (rejects lying/inverted poses) |
| `SMART_ATTEND_MIN_TORSO_PIXELS` | `8.0` | Minimum torso/limb length in pixels |
| `SMART_ATTEND_MIN_ACTIVITY_CONFIDENCE` | `0.55` | Minimum posture score to emit sitting/standing |
| `SMART_ATTEND_MIN_ACTIVITY_MARGIN` | `0.15` | Minimum gap between sitting and standing scores |
| `SMART_ATTEND_TRACK_IOU_THRESHOLD` | `0.30` | Minimum IoU to keep a track ID across frames |
| `SMART_ATTEND_TRACK_MAX_AGE_SECONDS` | `1.20` | Time before a lost track is discarded |
| `SMART_ATTEND_CAMERA_MOTION_COMPENSATION` | `true` | Enable background optical-flow pan compensation |
| `SMART_ATTEND_MOVING_SPEED_THRESHOLD` | `0.60` | Speed threshold in body heights per second |
| `SMART_ATTEND_MOVING_EXIT_RATIO` | `0.50` | Moving stays on until speed falls below threshold × ratio |
| `SMART_ATTEND_MOVING_ENTER_OBSERVATIONS` | `2` | Consecutive fast updates required to confirm `moving` |
| `SMART_ATTEND_SPEED_SMOOTHING_ALPHA` | `0.50` | EMA smoothing factor for speed |
| `SMART_ATTEND_SMOOTHING_WINDOW` | `30` | Maximum observations kept per track for voting |
| `SMART_ATTEND_SMOOTHING_WINDOW_SECONDS` | `1.0` | Maximum age of observations used in voting |
| `SMART_ATTEND_SMOOTHING_MIN_OBSERVATIONS` | `2` | Minimum recent observations required before emitting a label |
| `SMART_ATTEND_SMOOTHING_MIN_OBSERVATION_SECONDS` | `0.40` | Observation duration required before emitting a label |
| `SMART_ATTEND_GEMINI_API_KEY` | unset | Gemini API key for Phase 4 insights (`GEMINI_API_KEY` fallback) |
| `SMART_ATTEND_GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model used for insight generation |
| `SMART_ATTEND_GEMINI_TIMEOUT_SECONDS` | `30` | Gemini request timeout |

## Tests

From `services/vision`:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Current result: **69 tests passed** (29 Phase 1 tests, 25 Phase 2 backend tests covering the API, WebSocket hub, SQLite persistence/constraints, analytics aggregation, graceful shutdown, CORS, and the camera preview endpoint, plus 15 Phase 4 insight tests covering data-quality gating, prompt grounding, schema validation, persistence, regeneration, and provider/configuration errors). The Phase 2/4 test files run the API end-to-end through FastAPI's TestClient using fake camera/processor and fake insight generator fixtures; real webcam evidence is in `docs/phase2-webcam-evidence.json` and summarized in `docs/phase2-backend.md`. Live Gemini calls were not exercised because no API key was available in the test environment; see [`docs/phase4-insights.md`](docs/phase4-insights.md).

The frontend has `npm run lint` and `npm run build`; current result is lint-clean and a successful production build. Browser E2E details are in [`docs/phase3-frontend.md`](docs/phase3-frontend.md). Phase 4 insight-panel browser E2E with a live Gemini response was not run (no key available); the panel is covered by lint/build only so far.

## Measured verification results (2026-12-27, this machine)

Benchmarks were run on CPU only (`torch.cuda.is_available() == False`) using `image_size=512`. Evaluation fixtures were generated outside the repo (real COCO8-pose images and Ultralytics `bus.jpg` crops) because no controlled multi-person scene was physically available in front of the webcam. The "before" tracking/panning rows were re-measured with the previous tracker implementation on the same final fixtures for a like-for-like comparison.

### Actual FPS (30 frames per clip, wall clock)

| Scenario | Before (FPS) | After (FPS) | Inference after (ms/frame) | Max people detected |
|---|---|---|---|---|
| `people_2` (2-person still, real image) | 9.75 | 7.37 | 112.5 | 2 |
| `people_3` (3-person still, real image) | 8.07 | 7.53 | 118.0 | 3 |
| `people_4` (4-person still, real image) | 7.85 | 5.17 | 146.2 | 4 |
| `people_5` (5-person still, real image) | 7.89 | 6.52 | 113.8 | 5 |
| Live webcam index 0 (640×480) | 6.69 | 6.40 | 116.4 | 1–2 (uncontrolled) |

A repeat run of the improved code gave 7.53 / 6.32 / 5.95 / 5.97 / 6.11 FPS, so throughput varies roughly 5–8 FPS with CPU load. Inference time dominates (~112–146 ms/frame vs ~97–125 ms before); optical-flow estimation and prediction matching add per-frame work. **No FPS improvement is claimed**; the 2/3-person cases remain near the 5–10 FPS target lower end, while the 4-person case dipped to ~5.2 FPS in this run. Real-time FPS optimization is a Phase 2 task.

### Detection labels (30-frame static clips, summed over frames)

Before/after labels were identical: `people_2` 52 standing + 8 unknown; `people_3` 52 sitting + 26 standing + 12 unknown; `people_5` 26 sitting + 78 standing + 46 unknown (`people_4` 104 standing + 16 unknown). Detected max people stayed 2/3/4/5 respectively, `moving` stayed 0.

Live webcam limitations: the first baseline run had one close-up person (head/shoulders only), producing 15 `moving` + 15 `unknown`; an improved run on the same close-up condition produced 30 `unknown` and 0 `moving` at 6.11 FPS (no legs visible ⇒ posture correctly withheld, panning false positive gone). A later live rerun showed 2 detections and 15 `moving` + 21 `unknown`; the live scene was not controlled and this is not used to claim a deterministic improvement. No physical multi-person webcam test was possible.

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

In the crossing fixture person A is hidden behind B for 12 frames; frames where A's box is covered are excluded from ID scoring. The previous tracker issued a new ID when A reappeared; the improved tracker retains ID 2 via velocity prediction. The pillar-occlusion case still loses the ID because the last/re-emerging detections are clipped slivers (partial bbox), so IoU-based re-association fails; appearance re-identification is not implemented yet.

Generated fixture notes: crossing/close/occlusion clips are 960×540 composites of real `bus.jpg` person crops pasted over a static real background; panning is a 600×1800 panorama from `bus.jpg` translated across 35 frames; static control is a 5-person real still clip. These are verification fixtures only, stored outside the repository.

Other checks from the first verification still apply: `bus.jpg` finds 4 people; COCO `000000000077.jpg` finds 3 people (2 sitting, 1 standing); COCO `000000000049.jpg` finds 3 sitting people; full pipeline renders boxes/skeletons and times ~121–163 ms at `image_size` 480–640 on CPU.

These numbers are hardware-specific; they are not a claim of real-time performance on classroom footage with many people.

## Known limitations and honest notes

- **Occlusion ID recovery is still poor:** a person clipped by an occluder/desk loses their track ID on reappearance (measured 1 switch). Only short full-body occlusions are bridged by velocity prediction. There is no appearance/face re-identification.
- **Panning compensation is translation-only:** it uses background optical flow and assumes enough static texture outside person boxes. Zoom, rotation, very low-texture/dark scenes, or a frame dominated by moving people can defeat it or cause `moving` errors. It also adds CPU overhead.
- **Live webcam conditions varied:** no physical multi-person scene was available; multi-person counts, panning, crossing, and occlusion were evaluated on real-image-based composite fixtures. One person close-up produced `unknown` when legs were not visible, which is intended conservative behavior.
- Sitting/standing detection is a geometric heuristic using only 2D keypoints; desk occlusion, partial bodies, unusual camera angles, and crouching/kneeling produce `unknown` or may be misclassified. It does not determine attention, emotion, or intent.
- `moving` still depends on bbox stability; a fast gesture/upper-body motion without camera motion can trigger `moving` even if the person stays in place, and camera panning outside the optical-flow assumptions can still create false movement.
- Labels for nearby people can overlap in the OpenCV overlay.
- The CPU-only setup gives roughly 5–8 FPS at default `image_size=512`; the 4-person measured case reached ~5.2 FPS, at the lower edge of the PRD 5–10 FPS target.
- Models are not committed yet; this directory is not currently a git repository. `models/` is excluded from version control via `.gitignore` so weights must be fetched separately.
- Privacy: frames are processed in memory only; track IDs are session-local and temporary; no raw video, faces, or identity data is stored. Phase 2 SQLite stores only session metadata and activity counts every 5 seconds.
- Phase 2 scope: local single-process backend without authentication; one active session only; WebSocket updates are latest-only and detection payloads carry no frames. An active session's analytics count per-snapshot observations, not unique people over time, and must not be treated as attention/learning-quality evidence.
- Phase 4 scope: one stored AI insight per session (regeneration replaces it), generated only on explicit request; requires a Gemini API key on the backend and network access. Output structure is validated, but semantic grounding still depends on the model and should be reviewed by the teacher. No raw video, frames, keypoints, or track IDs are sent to Gemini.

## Phase 2 readiness notes (from Phase 1)

Phase 2 was implemented on top of the Phase 1 pipeline without resolving these CV items; they remain relevant before any real deployment: (1) occlusion/clipped-body ID recovery including lightweight appearance matching; (2) FPS optimization (lighter camera-motion estimation, reducing duplicate optical-flow cost, optional inference stride); (3) validation on real classroom/multi-person footage and camera angles instead of composite fixtures; and (4) license review of the AGPL-3.0 Ultralytics stack before any networked deployment. Do not treat the current posture/movement labels as reliable attendance or attention evidence yet.
