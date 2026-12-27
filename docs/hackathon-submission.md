# Smart Attend — Hackathon Submission Preparation Checklist

Date: 2026-12-27

Status: prepared for developer review; no commit, deployment, or external submission performed.

## 1. One-line pitch and elevator pitch

**Name:** Smart Attend

**Tagline:** *Beyond Attendance, Towards Classroom Intelligence.*

**One-liner:** Smart Attend is a privacy-conscious classroom activity monitor that turns a webcam feed into posture/movement counts, a live dashboard, and grounded, teacher-reviewed AI notes.

**30-second pitch:**

"Teachers notice changes in classroom dynamics but cannot consistently document them. Smart Attend uses local computer vision to estimate sitting, standing, moving, and unknown activity patterns, shows the trend on a dashboard, and generates an AI summary from aggregate counts only — no student identities, faces, or video are stored. It is an observation aid, not an attendance or attention-scoring system."

## 2. Submission content (copy-ready drafts, fill placeholders)

| Field | Draft / status |
|---|---|
| Project title | Smart Attend — AI-Powered Classroom Activity Analyzer |
| Tagline | Beyond Attendance, Towards Classroom Intelligence. |
| Team name / members | `[FILL: team name, member names, roles]` |
| Track / category | Artificial Intelligence & Machine Learning — Web Application |
| Repository URL | `[FILL: final Git remote URL]` |
| Demo video URL | `[FILL after recording]` |
| Live demo URL | `[OPTIONAL/FILL: not deployed; local demo only]` |
| Problem | Classroom activity changes are hard for a teacher to observe and document consistently; existing attendance tools do not describe visual activity dynamics. |
| Solution | Local webcam pose monitoring → aggregate posture/movement analytics → dashboard → grounded AI insight (OpenRouter-compatible, free router by default) from aggregate metrics only. |
| Target user | Teachers (single-user local MVP) |
| Core features | (1) Live monitoring with preview/overlay; (2) CV activity detection (`sitting`/`standing`/`moving`/`unknown`); (3) Activity analytics, trend, history; (4) Grounded AI classroom insights with quality gate and teacher disclaimer. |
| Tech stack | Python 3.12, FastAPI, OpenCV 5.1, Ultralytics YOLO11n Pose, SQLite, Next.js 16, React 19, Tailwind CSS 4, shadcn/ui, Recharts, OpenRouter-compatible Chat Completions API (`openrouter/free` default). |
| Architecture | One Next.js frontend + one local FastAPI backend + SQLite + optional OpenRouter-compatible AI API; see `docs/architecture.md`. |
| Innovation | Grounded AI constrained to deterministic aggregate metrics with data-quality gating, schema validation, and explicit non-inference rules; privacy-by-design (no frames/keypoints/track IDs stored or sent to AI). |
| Impact | Gives teachers a quick, privacy-conscious view of classroom activity changes as decision support, while explicitly refusing attention/emotion/student-risk judgements. |
| Limitations | Local loopback demo only; heuristic posture/moving; CPU ~5–8 FPS; occlusion ID loss; no auth/TLS; AGPL-3.0 model/licensing review needed; not production-ready. |
| AI usage disclosure | An external AI model via OpenRouter-compatible API (default free router) generates an advisory note only from stored aggregate metrics; deterministic CV/analytics do not use generative AI. |
| License disclosure | Ultralytics + YOLO11n-pose weights are AGPL-3.0; other direct dependencies are permissive (MIT/Apache-2.0/BSD/ISC). Project itself has no `LICENSE` file yet — `[DECIDE before publishing]`. |
| Data/privacy statement | No raw video/frames/faces/keypoints/track IDs stored; SQLite stores session metadata + 5 s aggregate counts + AI note text (plus internal model ID, not returned by API/UI); the AI provider receives aggregates only on explicit request. See `docs/privacy-security-audit.md`. |

## 3. Repository and documentation checklist

- [x] MVP code implemented across Phase 1–4.
- [x] Root `README.md` finalized with overview, problem, vision, features, architecture diagram, stack, install, env, backend/frontend setup, demo flow, testing evidence, limitations, privacy, license info.
- [x] `docs/architecture.md` created.
- [x] `docs/privacy-security-audit.md` created.
- [x] `docs/phase5-final-verification.md` created.
- [x] `docs/hackathon-submission.md` created (this file).
- [x] `PRD.md` retained as product source.
- [x] Phase 2/3/4 docs present; stale test counts corrected to current 72.
- [x] `.env.example` lists backend variables with empty key placeholder.
- [ ] `frontend/.env.example` visible to Git (unignored in `frontend/.gitignore`; needs commit).
- [ ] `frontend/README.md` optional polish (currently Next.js scaffold; root README is authoritative).
- [ ] Add project `LICENSE` and third-party notices (or decide private/AGPL-compatible release).
- [ ] Commit pending changes after developer review (CORS fix, docs, env example, gitignore).
- [ ] Push repository to submission remote `[FILL]`.
- [ ] Add screenshots to repo or submission portal (see section 6).
- [ ] Record demo video (see section 5).
- [ ] Fill team/member fields and submission URLs.

## 4. Demo environment pre-flight (do 30–60 minutes before)

### Software and data

- [ ] Python dependencies installed in an isolated venv/environment (`requirements.txt`); no AI provider SDK needed (stdlib `urllib` is used).
- [ ] `yolo11n-pose.pt` available at `services/vision/models/yolo11n-pose.pt` (or auto-download works with network).
- [ ] `frontend/node_modules` installed; `npm run build` succeeds.
- [ ] Backend test sanity: `python -m pytest -q` → 72 passed.
- [ ] Frontend lint sanity: `npm run lint` clean.
- [ ] OpenRouter key set in backend shell only: `$env:SMART_ATTEND_OPENROUTER_API_KEY = "..."` (never in frontend/repo/slides); default model `openrouter/free`.
- [ ] Test one live OpenRouter generation before the demo and confirm `200` + plausible insight; note session ID for backup. Keep provider/model details out of slides and UI (dashboard/API omit them by design).
- [ ] Check ports: backend 8000; frontend 3000 or 3001. Default CORS allows both `localhost` and `127.0.0.1` on 3000/3001. If another service occupies 3000 (e.g., Grafana), run `npm run dev -- -p 3001`.
- [ ] Close other camera apps (Teams/Zoom/Camera) so OpenCV can open webcam index 0.
- [ ] Good lighting, camera at front/side with full upper/full body visible; avoid close-up only (would correctly show `unknown`).
- [ ] Prepare a short real video clip as fallback source path if webcam fails.

### Start commands

Terminal 1 (backend):

```powershell
cd services\vision
$env:SMART_ATTEND_OPENROUTER_API_KEY = "your-key-here"
python -m uvicorn app.api.app:app --host 127.0.0.1 --port 8000
```

Terminal 2 (frontend):

```powershell
cd frontend
npm run dev
# or if port 3000 is occupied:
npm run dev -- -p 3001
```

Open `http://localhost:3000` (or `http://localhost:3001`). Confirm header shows backend online and WebSocket connected.

## 5. Demo script (target 5–7 minutes)

| Time | Step | What to say / show |
|---|---|---|
| 0:00–0:30 | Problem & vision | Teachers lack consistent visibility into classroom activity dynamics; attendance alone does not capture it. Smart Attend is an observation aid, not an attendance/attention scorer. |
| 0:30–1:00 | Architecture | Backend opens the webcam locally, runs YOLO11n-pose → posture/motion → temporal smoothing; browser receives detection metadata over WebSocket and polls a read-only JPEG preview; SQLite stores only 5 s aggregate counts. |
| 1:00–1:45 | Start monitoring | Click **Start**. Show live preview with bounding box overlay, live people count, and status. Point out labels (`sitting`/`standing`/`moving`/`unknown`) and explain `unknown` is used when pose evidence is insufficient. |
| 1:45–2:45 | Analytics | Let session run ≥15–20 s so several snapshots accumulate. Stop monitoring. Show activity overview, analytics summary, donut distribution, trend chart, session history row. Mention counts are per-snapshot observations, not unique students. |
| 2:45–3:45 | AI insight | Select the finished session (with sufficient data: ≥2 snapshots, ≥1 observation, ≥5 s). Show data-quality badge. Click **Generate insight**. Walk through title, severity, summary, observed pattern, recommendation, evidence, and the advisory disclaimer. Explain quality gate blocks insufficient data and only aggregates go to the AI provider. Do not show provider/model details on screen. |
| 3:45–4:30 | Privacy & grounded AI | No raw video/frames stored; no face/emotion/identity recognition; track IDs temporary and not stored; prompt forbids inventing numbers or inferring attention/emotion; output JSON is schema-validated; teacher decides. |
| 4:30–5:15 | Engineering evidence | Mention 72 passing tests, real webcam integration evidence, lint/build clean, 5–8 FPS CPU-only, measured limitations (occlusion ID loss, heuristic posture). Be explicit about what was not done (auth/TLS, production deployment, classroom-scale validation). |
| 5:15–6:00 | Roadmap & close | Next: authentication/multi-user, retention controls, live E2E/CI, better tracking/performance, real classroom validation, license review. Close with tagline. |

### Demo fallback plan

| Failure | Immediate fallback | What to say |
|---|---|---|
| AI 503 (key missing) | Check env/restart backend | "Insights require a backend key; core monitoring/analytics still works. Here is the setup path." |
| AI 502/timeout/network | Retry once; if still failing, show a previously generated real insight from the stored session | "The AI step is an external dependency with explicit error handling; no fabricated data is shown." |
| No snapshots / insufficient data (422) | Run session longer (≥15 s) before stopping, then select it | "The quality gate intentionally blocks insights without enough stored data." |
| Camera unavailable (503) | Start session with a local video path via API/curl (`{"camera_source": "path\\to\\clip.mp4"}`) | "The same pipeline accepts a video file; this is how we test deterministically." |
| Preview/CORS/backend unreachable | Confirm backend on 8000, frontend origin is 3000 or 3001; check `SMART_ATTEND_CORS_ORIGINS` | "Allowed origins default to localhost/127.0.0.1 on 3000 and 3001." |
| Port 3000 conflict | Use `npm run dev -- -p 3001` | Already supported in CORS defaults. |
| Close-up/body not fully visible → `unknown` | Step back / adjust camera; do not fake labels | "Conservative `unknown` is intended when pose evidence is missing." |

## 6. Screenshots / video evidence checklist

Capture real app screens (no mockups, no fabricated numbers):

- [ ] Dashboard live monitoring with preview + bbox overlay + status (redact or blur any real faces/classroom if needed — preferably use a consented demo scene or a synthetic/real-image fixture video).
- [ ] Session history + analytics charts with a finished session.
- [ ] AI insight panel with real generated insight and quality badge + disclaimer.
- [ ] Backend `/docs` OpenAPI page (optional engineering shot).
- [ ] Test output `72 passed` and lint/build success (optional).
- [ ] Architecture diagram from `docs/architecture.md`.

Video tips: 3–5 minutes, 1080p, clear narration, show Start → live → Stop → analytics → insight → limitations. Do not show API keys, personal paths, or real students' faces without consent. Include a privacy disclaimer in the video description.

## 7. Judging criteria mapping (talking points)

| Criterion | Talking points | Evidence |
|---|---|---|
| Problem relevance | Teacher observation/documentation gap; attendance ≠ classroom dynamics | `PRD.md`, README problem statement |
| Technical execution | End-to-end CV → REST/WS → SQLite → Next.js → AI provider; 72 tests; deterministic quality gate and JSON schema validation; graceful error handling | `docs/phase2-backend.md`, `docs/phase4-insights.md`, test files |
| Innovation | Grounded AI on aggregate metrics only; explicit non-inference prompt rules; privacy-by-design; honest `unknown` behavior | `insight_service.py` prompt + validation; audit |
| Feasibility | Runs locally on a laptop CPU; simple single-repo architecture; SQLite; low setup cost | README setup, measured CPU FPS |
| Impact & ethics | Helps teacher notice patterns as decision support; no identity/emotion/attention scoring; transparent limitations | Privacy audit, UI disclaimer |
| Completeness | Four MVP features working; docs + evidence + known limitations; rehearsal plan | Phase 5 verification report |
| Presentation | Clear teacher story, live demo, fallback plan, honest roadmap | This checklist |

## 8. Ethics, privacy, and claims guardrails

- Do **not** claim facial recognition, emotion detection, attendance identification, attention scoring, or learning-quality prediction — none are implemented.
- Do **not** claim real-time classroom accuracy from a single-person webcam test or composite fixtures; describe FPS and precision honestly (~5–8 FPS CPU-only; heuristic posture; occlusion ID losses).
- Live OpenRouter generation through the backend API was verified on 2026-12-27 (session `6410dbd6-40a0-4a7b-8560-4e3a8af061f7`, `200`, ~32 s); browser click-through with a live response and screenshot are still pending. Earlier user-reported Gemini validation predates the provider switch and should not be presented as validation of the current provider.
- Do **not** show real students' faces or identifiable footage without consent; use a consented teacher/demo scene or an appropriate local video fixture.
- Do **not** expose the backend port to public networks for the demo; keep `127.0.0.1`.
- Disclose AGPL-3.0 Ultralytics/model dependency and resolve project licensing before public distribution.

## 9. Post-demo / post-hackathon next steps

1. Resolve license and third-party notices; add `LICENSE`.
2. Add CI (pytest, lint, build) and automated browser E2E; capture sanitized live AI provider evidence.
3. Add authentication/roles, TLS guidance, CSRF protection, rate limits, and retention/delete controls.
4. Improve CV (occlusion re-association, performance) and validate on consented multi-person classroom footage.
5. Add consent/notice flow and configurable data-retention policy for third-party AI processing.
