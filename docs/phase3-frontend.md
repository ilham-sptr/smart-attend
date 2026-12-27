# Smart Attend — Phase 3 Frontend

Phase 3 adds a Next.js dashboard in `frontend/` for the Phase 2 FastAPI backend.

## Stack

- Next.js 16 (App Router) in **JavaScript**, React 19
- Tailwind CSS 4 with shadcn/ui primitives (Radix-based)
- Lucide icons for status/metadata
- Recharts for the activity distribution and trend charts
- No TypeScript, no server actions, no authentication

## Dashboard sections

The dashboard orchestrates backend state and renders four sections:

1. **Live monitoring** — backend health, WebSocket status, active session state, Start/Stop actions, preview frame, and detection overlays.
2. **Activity overview** — latest frame-level sample from the WebSocket payload: people count and per-activity counts.
3. **Activity analytics** — session filter, summary metrics, activity distribution (donut), and activity trend (line chart) from persisted snapshots.
4. **Session history** — persisted sessions with start/end, duration, snapshot summary, selection, refresh, and load-more pagination.

## Data flow

- REST: health, current session, session list, start/stop, session analytics.
- WebSocket: `/ws/monitoring`, `detection_update` payload only; frames are never sent.
- Preview: `GET /api/sessions/current/preview` returns the latest in-memory JPEG frame from the active backend session; the browser polls it and overlays bounding boxes from the WebSocket detections.
- All counts come from real backend detections/snapshots. There is no placeholder or fabricated data.

## Running

Backend, from `services/vision`:

```powershell
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

Frontend, from `frontend`:

```powershell
npm install
npm run dev
```

Or build and run the production server:

```powershell
npm run build
npm run start
```

Default frontend URL is `http://localhost:3000`; default backend URL is `http://127.0.0.1:8000`. If port 3000 is occupied, Next.js may use 3001 (or run `npm run dev -- -p 3001`); the backend CORS default allows both 3000 and 3001 on `localhost`/`127.0.0.1`.

## Environment

Backend:

- `SMART_ATTEND_CORS_ORIGINS` — comma-separated allowed browser origins. Default: `http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001`. Methods allowed: `GET, POST, OPTIONS`; exposes `X-Preview-Timestamp`.

Frontend:

- `NEXT_PUBLIC_BACKEND_URL` — backend base URL. Default: `http://127.0.0.1:8000`.

## Validation

Backend tests at Phase 3: **54 passed**. Current full suite after Phase 4: **72 passed** (see root `README.md` and `docs/phase4-insights.md`).

Frontend checks:

- `npm run lint`
- `npm run build`

Browser E2E (Playwright, local Electron/Edge or Chrome):

- All four sections render.
- Backend online and WebSocket connected states appear.
- An active session shows a blob preview image, four detection overlays, live activity counts, two Recharts surfaces, and history rows.
- Stop monitoring removes the preview and returns to idle.
- The analytics session filter switches between loaded sessions.

The E2E used a real Phase 1 video fixture as the session source; the browser did not open its own camera.

## Scope and limitations

Out of scope for Phase 3: authentication/multi-user, AI insight (implemented in Phase 4), school management, RTSP/CCTV/IoT, new model training, appearance re-identification, and database schema changes.

Known limitations:

- One active session and one camera source at a time.
- Snapshot-based analytics count per-snapshot observations, not unique people.
- Labels are posture/movement observations, not attention, identity, or learning-quality measures.
- The physical webcam scene is uncontrolled; fixture-based browser tests use real video files as session sources.
