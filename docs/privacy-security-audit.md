# Smart Attend — Privacy and Security Audit

Audit date: 2026-12-27

Scope: repository `D:\projects\smart-attend` at commit `ed04a85` plus uncommitted working-tree changes (CORS port 3001 fix and Phase 5 documentation).

Type: static code/config review of the local MVP; no penetration test, no dependency CVE database scan, no live OpenRouter network capture.

## 1. Executive summary

Within the reviewed scope, the implementation follows its data-minimisation design: **raw frames and video are not persisted, keypoints/track IDs are not stored, and no facial/emotion/identity recognition exists**. Only aggregate counts, session metadata, validated AI note text, and the internal model identifier are stored in local SQLite. The AI prompt contains aggregate metrics only; provider/model details are not exposed in the API response or dashboard.

The main residual risks are architectural rather than coding defects:

1. **No authentication, authorisation, CSRF protection, or TLS** — acceptable for a loopback-only hackathon demo, not for a LAN/public deployment.
2. **Local SQLite is unencrypted** and retains session timestamps, a camera/video source string, and aggregate snapshots until the database file is deleted; there is no in-app retention/privacy control.
3. **AI egress is a third-party processor dependency** — aggregate metrics and timestamps are sent to OpenRouter and its routed model provider on explicit user action; there is no consent notice/DPA in the app, and free models can have rate limits and data-use/training terms.
4. **No rate limiting** on `POST .../insights` or session endpoints — abuse/cost risk if the backend is exposed.
5. **Licensing risk**: Ultralytics/YOLO11n Pose is AGPL-3.0; the repository has no project `LICENSE` file yet, so distribution/network-use terms must be decided before publication.

No hardcoded API keys, tracked `.env`, tracked SQLite databases, or tracked model weights were found. No SQL injection, unsafe HTML rendering, secret exposure to the browser, or provider/model disclosure in the dashboard or API response was found in the reviewed code.

## 2. Data inventory and flow

| Data | Where it exists | Persisted? | Leaves the machine? | Reviewed evidence |
|---|---|---|---|---|
| Raw webcam/video frames | CV worker memory; latest frame copied into in-memory preview buffer | **No** | No (except visible camera content to viewers via polled preview; not sent to AI provider) | `monitoring_service.py:210-239` (`copy`, `imencode` in memory), `:458-459`; no `imwrite`/`VideoWriter` in `services/vision/app` |
| Bounding boxes, activity labels, confidence | WebSocket payload and preview overlay | **No** | No | `monitoring_service.py:492-514`; WS schema `schemas.py:40-52` |
| Pose keypoints | CV pipeline memory only; rendered on Phase 1 overlay | **No** | **No** (not in WS payload, DB, or AI prompt) | `detector.py`, `pose_estimator.py`; payload builder omits keypoints |
| Temporary track IDs | Session-local tracker; included in WS payload | **No** | No | `monitoring_service.py:491-506`; no track ID column in DB schema (`connection.py:10-54`) |
| Session metadata | SQLite `monitoring_sessions` | Yes: UUID, timestamps, status, `camera_source` string | No (unless DB is copied) | `connection.py:11-22`, `repository.py:51-133` |
| Aggregate activity snapshots | SQLite `activity_snapshots` (every 5 s) | Yes: counts only per timestamp | Aggregate metrics sent to AI provider only on insight generation | `connection.py:30-45`; `insight_service.py:266-293` |
| AI insight text | SQLite `session_insights` (`content_json`) + API response | Yes: title, summary, pattern, recommendation, severity, evidence, timestamp; internal `model` stored in DB but omitted from API response | Request sent to OpenRouter-compatible provider; validated content returned to browser | `connection.py:47-53`; `insight_service.py`; `routes.py` response schema |
| AI provider API key | Backend process environment | **No** (not in DB/repo) | No (sent only as Bearer auth header over HTTPS to the configured provider) | `insight_service.py`; frontend grep found no key/provider references |
| Frontend env / browser storage | `NEXT_PUBLIC_BACKEND_URL` build-time env; selected session state in React memory | No `localStorage`/`sessionStorage` usage found | Only to configured backend | `frontend/src/lib/api.js:1-6`; grep for storage APIs returned none |

### AI prompt contents (verified)

`InsightService.build_prompt` (`insight_service.py:266-293`) sends:

- session `started_at`, `ended_at`, `duration_seconds`;
- `snapshot_count`, `total_person_observations`, `average_people_count`;
- `activity_totals`, `activity_percentages`;
- deterministic `data_quality` level/reasons;
- up to 120 most recent time-series points (`timestamp`, `people_count`, sitting/standing/moving/unknown counts).

It does **not** send frames, images, video, keypoints, bounding boxes, track IDs, `camera_source`, API keys, provider/model names, or student identifiers. Prompt instructions forbid inventing data, inferring attention/emotion/intent, and identifying students (`insight_service.py:128-147`). This is enforced by prompt + output schema validation; it is not a hard guarantee against model error, so teacher review is required.

## 3. Findings

Severity reflects the current local-demo deployment model. If the backend is exposed beyond loopback, ratings for F-01/F-02/F-04 increase.

| ID | Finding | Severity (local demo) | Evidence | Recommendation |
|---|---|---|---|---|
| F-01 | No authentication/authorisation on REST or WebSocket; any process that can reach the backend can view the live preview, start/stop sessions, read history, and trigger AI provider calls | Medium (High if exposed) | `api/routes.py`, `api/websocket.py`, no auth dependency | Keep uvicorn bound to `127.0.0.1`; add auth/API keys and authorisation before any shared/LAN/cloud deployment |
| F-02 | No TLS; preview JPEG and analytics travel plaintext over loopback/LAN; AI provider call itself is HTTPS | Medium (High if exposed) | `uvicorn` HTTP default; `routes.py:161-176` | Use localhost only; terminate HTTPS and restrict origins/hosts for any remote use |
| F-03 | CORS allow-list is the only browser-origin control; defaults include `localhost`/`127.0.0.1` ports 3000 and 3001; `allow_headers=["*"]`; no credentials; CORS does not stop non-browser clients or simple cross-site POSTs (e.g., `POST /api/sessions/stop` has no body/custom header) | Low–Medium | `api/app.py:62-76`; `routes.py:119-135` | Keep default loopback; do not set `*`; add CSRF token/Origin check and auth if browser-exposed beyond localhost |
| F-04 | No rate limiting/quota on `POST /api/sessions/{id}/insights` or session start; repeated requests can trigger AI provider quota/rate limits or camera churn | Medium (if exposed) | `routes.py:227-260`; `insight_service.py:359-390` | Add per-session/user throttling and request quotas before shared use; monitor provider usage |
| F-05 | SQLite is unencrypted and has no retention/delete UI or automatic purge; `camera_source` can contain a local video file path | Low–Medium | `connection.py`, `repository.py`; no delete route in `routes.py` | Treat DB file as sensitive local data; document retention; add delete/retention policy for production; avoid storing full paths if not needed |
| F-06 | AI provider receives aggregate metrics + session timestamps; this is third-party processing (OpenRouter and the routed model provider), may cross jurisdictions, and free models may have data-use/training terms; no in-app consent/notice or provider DPA | Medium (privacy governance) | `insight_service.py`; provider/model details hidden from UI/API | Inform users before generation; review OpenRouter/provider terms, privacy settings, and region; disable insights if third-party processing is not acceptable; only explicit user action triggers it |
| F-07 | AI output semantic grounding relies on prompt + JSON schema, not fact verification; a model can still produce an unsupported statement within schema | Medium (product/safety) | `insight_service.py:150-170`, `:128-147`; UI disclaimer `insights-panel.jsx:381` | Keep teacher-review disclaimer; treat insights as advisory; do not automate decisions from them; consider adding deterministic evidence cross-checks later |
| F-08 | Logging: provider failure message (`logger.warning(..., exc)`) and exception tracebacks are logged server-side; no code path logs the prompt or API key, but provider error strings could contain request metadata | Low | `routes.py:255-256`; `insight_service.py:374-376`; grep of logger calls | Keep backend logs local; review log retention; avoid logging full exception payloads in production |
| F-09 | No project `LICENSE`; Ultralytics package and YOLO11n-pose weights are AGPL-3.0; AGPL network-use obligations may apply if the service is distributed or offered over a network | Medium (legal/compliance) | `README.md` model section; package metadata `License: AGPL-3.0`; `Test-Path LICENSE` = false | Decide project license and third-party notices; get legal review; consider AGPL-compatible release or commercial Ultralytics license before public deployment |
| F-10 | Dependency/supply-chain assurance: direct dependencies pinned, frontend has `package-lock.json`; no automated CVE/SCA scan or CI in repo; shared global Python env has unrelated package conflicts reported by `pip check` (databricks/mlflow/selenium), not project requirements | Low | `requirements.txt`, `frontend/package.json`; no CI config | Use an isolated venv, run `pip-audit`/`npm audit` in CI, pin hashes/lockfile; ignore unrelated global conflicts |
| F-11 | Browser preview polling sends the latest frame to any client allowed by origin/network; preview is not authenticated and can be cached only with `no-store` | Low–Medium (depends on exposure) | `routes.py:161-176`; `monitoring_service.py:224-239` | Same as F-01/F-02; for demo keep loopback and stop camera when not monitoring |
| F-12 | Arbitrary local path in `camera_source` is passed to OpenCV capture; local API user can ask backend to open any readable video/image path supported by OpenCV | Low (local only) | `schemas.py:13-20`; `monitoring_service.py:290-300` | Restrict allowed source directories/types if API is ever multi-user or remote; validate/allow-list paths |

## 4. Security controls confirmed present

- **Secrets hygiene:** `.env` is ignored at root (`gitignore`), `frontend/.gitignore` ignores `.env*`; tracked env file is only root `.env.example` with empty key; `git ls-files` found no `.env`, `.db`, `.sqlite3`, or `.pt`; `git log --all -p` search for known Google API key prefix (`AIza...`) found no match; frontend source grep found no AI provider/model/API-key/password/token references.
- **Frontend XSS surface:** React text rendering escapes model/DOM values; no `dangerouslySetInnerHTML` usage found; AI insight fields are rendered as text, not HTML/markdown. Links are not generated from model output.
- **SQL injection:** all SQL statements in `connection.py`/`repository.py` use fixed strings and bound parameters for user/session values.
- **Input validation:** Pydantic schemas bound request/response fields; insight output has strict keys/lengths/enums (`insight_service.py:67-77`); session list pagination bounded (`limit` 1–200, `offset` ≥0); snapshot DB checks enforce non-negative counts and sum consistency.
- **Error handling:** insight provider/validation errors return generic `502` to clients while details stay in server logs; missing key returns `503` setup hint; insufficient data blocks provider call with `422`; no stack traces sent to browser.
- **Session isolation/state integrity:** one active session enforced by service lock + SQLite partial unique index; stale sessions recovered on startup; network clients cannot push data into camera/processor over WebSocket (send-only handler).
- **Privacy by design:** no face/emotion/recognition code; no raw frame persistence; latest-only WS payload; preview cleared on stop; camera released on stop/shutdown/shutdown errors; bounded shutdown avoids hung camera locks.

## 5. Privacy principles assessment

| Principle | Status | Notes |
|---|---|---|
| Lawfulness/consent | **Not implemented** | No in-app notice/consent for camera monitoring or third-party AI processing. Deployment owner must obtain consent and provide notice per applicable rules (e.g., school policy, local privacy law). |
| Purpose limitation | **Designed** | Metrics used for classroom activity observation and advisory insight only. |
| Data minimisation | **Strong** | No frames/video/keypoints/identities stored; aggregate counts only; AI provider receives aggregates. |
| Accuracy | **Caveated** | Posture/movement heuristics are approximate; `unknown` used conservatively; UI/AI state labels are not attention/learning measures. |
| Storage limitation | **Weak** | SQLite has no automatic expiry or delete endpoint; data remains until the DB file is removed. |
| Integrity/confidentiality | **Local-only** | No auth/TLS/encryption at rest; rely on OS account/file permissions and loopback binding. |
| Accountability | **Partial** | Docs disclose design/limitations; no privacy policy, DPA, incident log, or retention owner. |
| Individual rights | **Not implemented** | No export/delete UI or session deletion API; deleting the DB removes records but is manual. |
| Transparency | **Partial** | README/UI describe AI limits and "not attention/emotion/learning-quality"; no explicit third-party AI provider notice in UI; provider/model identity is intentionally not shown. |

## 6. Residual risk matrix

| Risk | Likelihood (local demo) | Impact | Mitigation in demo |
|---|---|---|---|
| Unauthorised camera/preview access | Low on loopback, Medium on LAN | High privacy | Bind `127.0.0.1`; do not expose port; stop session when done |
| Secret leak via Git | Low (verified) | High | Keep `.env` ignored; never put key in frontend; rotate key if leaked |
| AI provider quota/rate-limit abuse | Low on loopback, High if public | Medium availability/cost | Local-only; limit calls; configure provider quotas/rate limits and monitor free-tier limits |
| Sensitive aggregate/timestamp exposure via DB | Medium | Medium | Store DB locally; delete `services/vision/data/` after demo if not needed |
| Misinterpretation of labels/insights | Medium | Medium–High | Teacher-review disclaimer; present as posture/movement only; never automate decisions |
| AGPL non-compliance on distribution | Medium | High legal | Resolve license/notices before publishing or hosting publicly |
| Model/provider outage during demo | Medium | Low–Medium | Pre-test key/network; show fallback error state; pre-generated real insight backup |

## 7. Recommended actions before wider deployment (not implemented in MVP)

1. Add authentication/authorisation, CSRF protection, host validation, and TLS; bind only to intended interface.
2. Add rate limits, provider quotas, audit logging, and explicit consent/notice for third-party AI processing.
3. Add data retention/deletion policy and endpoint; encrypt or protect local DB; document backup handling.
4. Review AGPL-3.0 obligations and add project `LICENSE` + third-party notices; consider a model/licence with clearer commercial terms if needed.
5. Add automated dependency/CVE scanning and CI checks (tests, lint, build).
6. Keep local-only demo scope explicit in README and submission materials; do not present this as production-ready.

## 8. Verdict

**Privacy/security posture for the hackathon local MVP:** acceptable for a supervised, loopback-only demonstration with a teacher-operated camera and explicitly labelled advisory AI. **Not acceptable for public, multi-user, or network-exposed deployment** without the actions in section 7.
