# Smart Attend — Phase 4 AI Insights

Phase 4 adds grounded Gemini-powered classroom insights on top of the Phase 2/3 analytics and dashboard.

## What was implemented

- **Backend insight service** (`services/vision/app/services/insight_service.py`)
  - Deterministic data-quality assessment (no LLM involved).
  - Prompt builder that sends only aggregate metrics (totals, percentages, duration, snapshot trend) to Gemini.
  - JSON response parsing and Pydantic schema validation.
  - Explicit error classes for missing configuration, insufficient data, and provider/validation failures.
- **Persistence**: per-session insights are stored in the new `session_insights` table (`services/vision/app/database/connection.py`) through `SessionRepository.get_insight` / `upsert_insight`. Regenerating a session's insight replaces the stored row; deleting a session cascades to its insight.
- **REST endpoints**:
  - `GET /api/sessions/{session_id}/insights` — returns the stored insight (or `null`) plus current data quality and `can_generate`.
  - `POST /api/sessions/{session_id}/insights` — generates, validates, stores, and returns an insight.
- **Frontend AI insights panel** (`frontend/src/components/dashboard/insights-panel.jsx`) with loading, empty, insufficient-data, success, error/retry, and live-refresh states.
- **Stability fix**: stopping a session that already ended in `error` (for example, camera failure) now returns `409 No active session` instead of returning the errored record.

## Provider configuration

Gemini is called with the official `google-genai` SDK. The backend reads:

| Variable | Default | Purpose |
|---|---|---|
| `SMART_ATTEND_GEMINI_API_KEY` | unset | Gemini API key (falls back to `GEMINI_API_KEY`) |
| `SMART_ATTEND_GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `SMART_ATTEND_GEMINI_TIMEOUT_SECONDS` | `30` | Request timeout |

The key stays on the backend and is never sent to the browser or logs. If the key is missing, the backend still starts and serves analytics; `POST .../insights` returns `503` with a setup instruction.

## Data sufficiency and quality

An insight is only generated after the stored analytics meet minimum requirements (defaults, all configurable in `InsightConfig`):

- At least 2 activity snapshots.
- At least 1 person observation.
- Session duration of at least 5 seconds.

When requirements are not met, `POST` returns `422` with the unmet reasons, and the dashboard disables the Generate button.

Data quality is computed deterministically from stored metrics:

- `insufficient` — minimum requirements are not met.
- `low` — sparse snapshots/duration, or more than half of observations are `unknown`.
- `medium` — at least 4 snapshots, 15 seconds, and unknown share at most 50%.
- `high` — at least 12 snapshots, 60 seconds, and unknown share at most 25%.

Snapshot observations are point-in-time counts, not unique people.

## Grounding rules in the prompt

The prompt includes the deterministic metrics JSON and explicit instructions to:

- Use only numbers present in the provided data and never invent counts/timestamps/events.
- Never claim to see images or video; only aggregate metrics are sent.
- Never infer attention, concentration, emotion, psychological state, intent, or academic risk.
- Never identify or label individual students.
- Treat counts as per-snapshot observations, not unique students.
- Keep recommendations advisory for teacher review, with no automatic action.
- Return a single JSON object with the required keys: `title`, `summary`, `observed_pattern`, `recommendation`, `severity` (`low`/`medium`/`high`), and `evidence` (1–6 statements).

The time series included in the prompt is capped to the most recent 120 snapshot points to bound prompt size.

## Response validation

Gemini output is parsed as JSON (code fences tolerated) and validated by `InsightContent`:

- `title`: 1–120 chars.
- `summary`, `observed_pattern`, `recommendation`: 1–800 chars.
- `severity`: `low` | `medium` | `high`.
- `evidence`: 1–6 non-empty strings, each at most 300 chars.

Invalid JSON, schema violations, empty responses, provider exceptions, and timeouts return `502` with a generic user message; internal details are logged server-side and nothing is persisted.

## API errors

| Status | Meaning |
|---|---|
| `200` | Stored insight / generated insight returned |
| `404` | Session not found |
| `422` | Not enough stored data to generate an insight |
| `502` | Gemini failed or returned an invalid response |
| `503` | Gemini API key is not configured on the backend |

## Frontend behavior

- Uses the selected session from the shared dashboard selection (analytics filter or session history).
- Shows session data-quality badge, snapshot/observation/duration counts, and blocking reasons.
- Generate/Regenerate button is disabled while insufficient data or while a request is running.
- While the selected session is live, data quality is refreshed every 5 seconds; existing insights remain visible.
- Displays title, model/timestamp, severity badge, summary, observed pattern, recommendation, and evidence list.
- Distinguishes load errors (with retry), stale-refresh warnings, generation errors, waiting-for-data, and no-insight states.
- Includes an explicit notice that AI output is derived only from stored posture/movement counts and is not an attention, emotion, or learning-quality judgment.

## Validation performed

Commands run from the repository:

```powershell
# services/vision
python -m pytest -q
# 69 passed

# frontend
npm run lint
npm run build
# lint clean; production build succeeded
```

Backend tests (`services/vision/tests/test_backend_insights.py`, 15 tests) cover:

- Unknown session `404` on both endpoints.
- Insufficient snapshots / zero person observations reported and blocked with `422`.
- Successful generation: grounded prompt contents (real totals included; no frames/keypoints/bbox/track IDs), schema-validated response, and SQLite persistence.
- Regeneration replaces the stored insight.
- Invalid JSON, wrong severity, missing evidence, empty evidence, and empty responses return `502` without persistence.
- Provider exception returns `502`.
- Missing API key returns `503` with setup guidance.
- Fenced JSON parsing and environment configuration parsing.
- Deterministic quality levels.

## Not verified in this environment

- **Live Gemini API call**: no `SMART_ATTEND_GEMINI_API_KEY` / `GEMINI_API_KEY` was available in the environment, so the real network call to Gemini was not exercised. The generation path was verified with an injected fake generator through the HTTP API; the SDK call path is implemented but must be checked once a key is configured.
- **Browser E2E with a live Gemini response**: not run because no key/backend run was available for a real generation request. Frontend static checks (`lint`, `build`) passed.

## Scope and limitations

- One stored insight per session (most recent regeneration).
- Insights are generated on explicit user request, not automatically.
- Gemini is an external network dependency; response latency and availability are outside the app's control.
- Schema validation ensures structure, not perfect semantic grounding; evidence should still be reviewed by the teacher, and the UI states this.
- Out of scope: authentication/multi-user, school management, RTSP/CCTV/IoT, facial recognition, and attendance identification.
