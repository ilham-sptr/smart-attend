# Smart Attend — Phase 4 AI Insights

Phase 4 adds grounded AI-powered classroom insights on top of the Phase 2/3 analytics and dashboard. The original PRD named Gemini; the implementation now uses an **OpenRouter-compatible Chat Completions API** with a free model router by default so the demo does not require a Gemini key. Provider/model details are kept server-side and are not shown in the dashboard or API response.

## What was implemented

- **Backend insight service** (`services/vision/app/services/insight_service.py`)
  - Deterministic data-quality assessment (no LLM involved).
  - Prompt builder that sends only aggregate metrics (totals, percentages, duration, snapshot trend) to the provider.
  - JSON response parsing and Pydantic schema validation.
  - Explicit error classes for missing configuration, insufficient data, and provider/validation failures.
- **Persistence**: per-session insights are stored in the `session_insights` table (`services/vision/app/database/connection.py`) through `SessionRepository.get_insight` / `upsert_insight`. Regenerating a session's insight replaces the stored row; deleting a session cascades to its insight. The internal `model` column stores the configured model for audit, but is not returned by the API.
- **REST endpoints**:
  - `GET /api/sessions/{session_id}/insights` — returns the stored insight (or `null`) plus current data quality and `can_generate`.
  - `POST /api/sessions/{session_id}/insights` — generates, validates, stores, and returns an insight.
- **Frontend AI insights panel** (`frontend/src/components/dashboard/insights-panel.jsx`) with loading, empty, insufficient-data, success, error/retry, and live-refresh states. It shows the generated timestamp and content but never shows provider/model details.
- **Stability fix**: stopping a session that already ended in `error` (for example, camera failure) now returns `409 No active session` instead of returning the errored record.

## Provider configuration

The backend calls `{base_url}/chat/completions` with Python's standard library `urllib` (no extra SDK dependency). It sends Bearer authentication, `Content-Type: application/json`, and `X-OpenRouter-App-Visibility: hidden` (prevents public app attribution on OpenRouter). Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `SMART_ATTEND_OPENROUTER_API_KEY` | unset | OpenRouter API key (falls back to `OPENROUTER_API_KEY`) |
| `SMART_ATTEND_OPENROUTER_MODEL` | `openrouter/free` | Model identifier; server-side only (not returned by API/UI) |
| `SMART_ATTEND_OPENROUTER_TIMEOUT_SECONDS` | `60` | Request timeout; must be positive |
| `SMART_ATTEND_OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter-compatible API base URL |

The key stays on the backend and is never sent to the browser, API responses, prompt, or logs. If the key is missing, the backend still starts and serves analytics; `POST .../insights` returns `503` with a generic setup hint that does not name the provider, model, or environment variable. Free OpenRouter models may be rate-limited or unavailable; review OpenRouter/model data-use terms before sending real classroom metrics. Request uses `temperature=0.2`, `max_tokens=4096`, and `reasoning: {"effort": "minimal"}` (reasoning tokens count against `max_tokens`; some free-routed models may still spend the budget reasoning and return empty content, which is rejected as `502`). No provider-specific JSON-mode flag is assumed, so JSON is enforced by the prompt plus tolerant parsing/validation.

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

The time series included in the prompt is capped to the most recent 120 snapshot points to bound prompt size. No frames, keypoints, bounding boxes, track IDs, `camera_source`, API key, or provider/model identifiers are placed in the prompt.

## Response validation and privacy

The provider response content is parsed as JSON (code fences tolerated) and validated by `InsightContent`:

- `title`: 1–120 chars.
- `summary`, `observed_pattern`, `recommendation`: 1–800 chars.
- `severity`: `low` | `medium` | `high`.
- `evidence`: 1–6 non-empty strings, each at most 300 chars.

Invalid JSON, schema violations, empty responses, provider HTTP/network errors, and timeouts return `502` with a generic user message; internal details are logged server-side and nothing is persisted. API responses omit the stored `model` and any provider/free-tier wording; UI copy says only "AI".

## API errors

| Status | Meaning |
|---|---|
| `200` | Stored insight / generated insight returned |
| `404` | Session not found |
| `422` | Not enough stored data to generate an insight |
| `502` | AI provider failed or returned an invalid response |
| `503` | AI provider API key is not configured on the backend |

## Frontend behavior

- Uses the selected session from the shared dashboard selection (analytics filter or session history).
- Shows session data-quality badge, snapshot/observation/duration counts, and blocking reasons.
- Generate/Regenerate button is disabled while insufficient data or while a request is running.
- While the selected session is live, data quality is refreshed every 5 seconds; existing insights remain visible.
- Displays title, generated timestamp, severity badge, summary, observed pattern, recommendation, and evidence list. It does **not** display provider or model names.
- Distinguishes load errors (with retry), stale-refresh warnings, generation errors, waiting-for-data, and no-insight states.
- Includes an explicit notice that AI output is derived only from stored posture/movement counts and is not an attention, emotion, or learning-quality judgment.

## Validation performed

Commands run from the repository:

```powershell
# services/vision
python -m pytest -q
# 72 passed

# frontend
npm run lint
npm run build
# lint clean; production build succeeded
```

Backend tests (`services/vision/tests/test_backend_insights.py`, 18 tests) cover:

- Unknown session `404` on both endpoints.
- Insufficient snapshots / zero person observations reported and blocked with `422`.
- Successful generation: grounded prompt contents (real totals included; no frames/keypoints/bbox/track IDs), schema-validated response, and SQLite persistence.
- Regeneration replaces the stored insight.
- Invalid JSON, wrong severity, missing evidence, empty evidence, and empty responses return `502` without persistence.
- Provider exception returns `502`; HTTP error returns generic `502`; invalid payload returns `502`.
- Missing API key returns `503` with a generic setup hint and no provider/model name.
- OpenRouter request construction via mocked `urlopen`: URL, Bearer auth, hidden attribution header, timeout, model/messages body, prompt contents; internal DB model stored but omitted from API response.
- Fenced JSON parsing, environment configuration parsing (key fallback, model, timeout, base URL), and deterministic quality levels.

## Live validation performed (2026-12-27)

- **Live OpenRouter API call: passed.** Using the project owner's real key, `POST /api/sessions/6410dbd6-40a0-4a7b-8560-4e3a8af061f7/insights` returned `200` in ~32 s and persisted a schema-valid insight. The response contained no `model` or provider wording; the internal SQLite row stored `openrouter/free`.
- **Free-router failure found during live testing and fixed:** the first attempt returned `502` because the dynamically routed free model spent the entire `max_tokens=1024` budget on reasoning and returned empty content with `finish_reason='length'`. The request now uses `max_tokens=4096`, `reasoning: {"effort": "minimal"}`, and a 60 s default timeout; the retry succeeded.
- **Browser click-through with a live response:** not re-run by the agent after the provider switch (live validation was API-level); frontend static checks (`lint`, `build`) passed. A sanitized browser run should be captured during rehearsal.

## Scope and limitations

- One stored insight per session (most recent regeneration).
- Insights are generated on explicit user request, not automatically.
- The AI provider is an external network dependency; response latency, rate limits, model availability, and output reliability are outside the app's control. Free-tier models can vary in JSON adherence; invalid responses are rejected and not persisted.
- Schema validation ensures structure, not perfect semantic grounding; evidence should still be reviewed by the teacher, and the UI states this.
- Out of scope: authentication/multi-user, school management, RTSP/CCTV/IoT, facial recognition, and attendance identification.
