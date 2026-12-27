export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export const WS_URL = `${API_BASE_URL.replace(/^http/i, "ws")}/ws/monitoring`;
export const PREVIEW_URL = `${API_BASE_URL}/api/sessions/current/preview`;

export class ApiError extends Error {
  constructor(message, { status = 0, code = "error", metadata = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.metadata = metadata;
  }
}

function extractDetail(payload, fallback) {
  if (!payload) return fallback;
  if (typeof payload.detail === "string") return payload.detail;
  if (Array.isArray(payload.detail)) {
    return payload.detail
      .map((item) => item?.msg || "Invalid request")
      .join("; ");
  }
  return fallback;
}

async function request(path, { method = "GET", body, signal, timeoutMs = 8000 } = {}) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const abortFromCaller = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", abortFromCaller, { once: true });
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
      signal: controller.signal,
    });
    const text = await response.text();
    let payload = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch {
        payload = null;
      }
    }
    if (!response.ok) {
      const fallback = `Request failed with HTTP ${response.status}`;
      throw new ApiError(extractDetail(payload, fallback), {
        status: response.status,
        code: "http",
        metadata: payload,
      });
    }
    return payload;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (signal?.aborted && !timedOut) throw error;
    if (timedOut) {
      throw new ApiError("The backend did not respond in time.", {
        code: "timeout",
      });
    }
    throw new ApiError(
      `Cannot reach the backend at ${API_BASE_URL}. Check that the FastAPI server is running.`,
      { code: "network" },
    );
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", abortFromCaller);
  }
}

export function fetchHealth({ signal } = {}) {
  return request("/api/health", { timeoutMs: 4000, signal });
}

export function fetchCurrentSession({ signal } = {}) {
  return request("/api/sessions/current", { timeoutMs: 6000, signal });
}

export function fetchSessions({ limit = 10, offset = 0, signal } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return request(`/api/sessions?${params.toString()}`, { timeoutMs: 8000, signal });
}

export function fetchSessionAnalytics(sessionId, { signal } = {}) {
  return request(`/api/sessions/${encodeURIComponent(sessionId)}/analytics`, {
    timeoutMs: 8000,
    signal,
  });
}

export function fetchSessionInsight(sessionId, { signal } = {}) {
  return request(`/api/sessions/${encodeURIComponent(sessionId)}/insights`, {
    timeoutMs: 8000,
    signal,
  });
}

export function generateSessionInsight(sessionId) {
  return request(`/api/sessions/${encodeURIComponent(sessionId)}/insights`, {
    method: "POST",
    timeoutMs: 60000,
  });
}

export function startSession() {
  return request("/api/sessions/start", { method: "POST", timeoutMs: 60000 });
}

export function stopSession() {
  return request("/api/sessions/stop", { method: "POST", timeoutMs: 20000 });
}

export function fetchPreviewFrame({ signal } = {}) {
  const url = `${PREVIEW_URL}?t=${Date.now()}`;
  return fetch(url, { cache: "no-store", signal });
}
