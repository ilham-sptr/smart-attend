"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  fetchCurrentSession,
  fetchHealth,
  fetchSessions,
  startSession,
  stopSession,
} from "@/lib/api";
import {
  CURRENT_POLL_INTERVAL_MS,
  HEALTH_POLL_INTERVAL_MS,
  SESSION_PAGE_SIZE,
} from "@/lib/constants";
import { useMonitoringSocket } from "@/hooks/useMonitoringSocket";
import { usePreviewFrame } from "@/hooks/usePreviewFrame";
import { useSessionSummaries } from "@/hooks/useSessionSummaries";
import { ActivityAnalytics } from "./activity-analytics";
import { ActivityOverview } from "./activity-overview";
import { DashboardHeader } from "./dashboard-header";
import { InsightsPanel } from "./insights-panel";
import { LiveMonitoring } from "./live-monitoring";
import { SessionHistory } from "./session-history";

const INITIAL_HEALTH = { status: "checking", data: null, error: null, checkedAt: null };
const INITIAL_CURRENT = { status: "loading", session: null, error: null };
const INITIAL_SESSIONS = {
  items: [],
  status: "loading",
  error: null,
  hasMore: false,
  loadingMore: false,
};
const INITIAL_ACTION = { pending: null, error: null, cameraUnavailable: false };

export function Dashboard() {
  const [health, setHealth] = useState(INITIAL_HEALTH);
  const [current, setCurrent] = useState(INITIAL_CURRENT);
  const [sessionsState, setSessionsState] = useState(INITIAL_SESSIONS);
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [action, setAction] = useState(INITIAL_ACTION);
  const [summariesTick, setSummariesTick] = useState(0);
  const [detailRefreshKey, setDetailRefreshKey] = useState(0);

  const healthRef = useRef("checking");
  const currentRef = useRef(null);
  const currentSeq = useRef(0);
  const sessionsSeq = useRef(0);
  const actionInFlight = useRef(false);

  const { connection, payload: livePayload } = useMonitoringSocket();
  const activeSession = current.session;
  const activeSessionId = activeSession?.id ?? null;
  const preview = usePreviewFrame(Boolean(activeSession));

  const refreshHealth = useCallback(async () => {
    const previous = healthRef.current;
    try {
      const data = await fetchHealth();
      healthRef.current = "ok";
      setHealth({ status: "ok", data, error: null, checkedAt: Date.now() });
      return { status: "ok", recovered: previous === "offline" };
    } catch (error) {
      healthRef.current = "offline";
      setHealth({ status: "offline", data: null, error, checkedAt: Date.now() });
      return { status: "offline", error, recovered: false };
    }
  }, []);

  const loadCurrent = useCallback(async ({ force = false, silent = true } = {}) => {
    if (!force && actionInFlight.current) return null;
    const seq = ++currentSeq.current;
    if (!silent) {
      setCurrent((previous) => ({
        status: previous.session ? previous.status : "loading",
        session: previous.session ?? null,
        error: null,
      }));
    }
    try {
      const data = await fetchCurrentSession();
      if (seq !== currentSeq.current) return null;
      const nextSession = data?.active && data.session ? data.session : null;
      const previousSession = currentRef.current;
      currentRef.current = nextSession;
      setCurrent({ status: "ready", session: nextSession, error: null });
      if (nextSession) {
        setSelectedSessionId((previous) => previous ?? nextSession.id);
      }
      return { session: nextSession, ended: Boolean(previousSession && !nextSession) };
    } catch (error) {
      if (seq !== currentSeq.current) return null;
      setCurrent((previous) => ({
        status: previous.session ? "ready" : "error",
        session: previous.session ?? null,
        error,
      }));
      return { error };
    }
  }, []);

  const refreshSessions = useCallback(async ({ silent = false } = {}) => {
    const seq = ++sessionsSeq.current;
    setSessionsState((previous) => ({
      ...previous,
      status: silent ? previous.status : previous.items.length ? "refreshing" : "loading",
      error: null,
      loadingMore: false,
    }));
    try {
      const data = await fetchSessions({ limit: SESSION_PAGE_SIZE, offset: 0 });
      if (seq !== sessionsSeq.current) return;
      const items = Array.isArray(data?.sessions) ? data.sessions : [];
      setSessionsState({
        items,
        status: "ready",
        error: null,
        hasMore: items.length === SESSION_PAGE_SIZE,
        loadingMore: false,
      });
      setSelectedSessionId((previous) => previous ?? items[0]?.id ?? null);
    } catch (error) {
      if (seq !== sessionsSeq.current) return;
      setSessionsState((previous) => ({
        ...previous,
        status: previous.items.length ? "ready" : "error",
        error,
        loadingMore: false,
      }));
    }
  }, []);

  const loadMoreSessions = useCallback(async () => {
    if (sessionsState.loadingMore || !sessionsState.hasMore) return;
    const seq = sessionsSeq.current;
    const offset = sessionsState.items.length;
    setSessionsState((previous) => ({ ...previous, loadingMore: true, error: null }));
    try {
      const data = await fetchSessions({ limit: SESSION_PAGE_SIZE, offset });
      if (seq !== sessionsSeq.current) return;
      const incoming = Array.isArray(data?.sessions) ? data.sessions : [];
      setSessionsState((previous) => {
        const seen = new Set(previous.items.map((item) => item.id));
        const merged = [
          ...previous.items,
          ...incoming.filter((item) => !seen.has(item.id)),
        ];
        return {
          ...previous,
          items: merged,
          hasMore: incoming.length === SESSION_PAGE_SIZE,
          loadingMore: false,
          error: null,
        };
      });
    } catch (error) {
      if (seq !== sessionsSeq.current) return;
      setSessionsState((previous) => ({
        ...previous,
        loadingMore: false,
        error,
      }));
    }
  }, [sessionsState.hasMore, sessionsState.items.length, sessionsState.loadingMore]);

  useEffect(() => {
    let cancelled = false;
    const bootstrap = async () => {
      await refreshHealth();
      if (cancelled) return;
      await loadCurrent({ force: true, silent: false });
      if (cancelled) return;
      await refreshSessions({ silent: false });
    };
    bootstrap();

    const healthTimer = setInterval(async () => {
      const result = await refreshHealth();
      if (cancelled) return;
      if (result.recovered) {
        await loadCurrent({ force: true, silent: true });
        if (!cancelled) await refreshSessions({ silent: true });
        if (!cancelled) setDetailRefreshKey((value) => value + 1);
      }
    }, HEALTH_POLL_INTERVAL_MS);

    const handleOnline = () => {
      refreshHealth();
    };
    window.addEventListener("online", handleOnline);

    return () => {
      cancelled = true;
      clearInterval(healthTimer);
      window.removeEventListener("online", handleOnline);
    };
  }, [loadCurrent, refreshHealth, refreshSessions]);

  useEffect(() => {
    const timer = setInterval(async () => {
      if (actionInFlight.current || healthRef.current !== "ok") return;
      const result = await loadCurrent({ silent: true });
      if (result?.ended) {
        setDetailRefreshKey((value) => value + 1);
        setSummariesTick((value) => value + 1);
        refreshSessions({ silent: true });
      }
    }, CURRENT_POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [loadCurrent, refreshSessions]);

  useEffect(() => {
    if (!activeSessionId) return undefined;
    const timer = setInterval(() => setSummariesTick((value) => value + 1), 5000);
    return () => clearInterval(timer);
  }, [activeSessionId]);

  const handleStart = useCallback(async () => {
    if (actionInFlight.current) return;
    actionInFlight.current = true;
    currentSeq.current += 1;
    setAction({ pending: "start", error: null, cameraUnavailable: false });
    try {
      const session = await startSession();
      actionInFlight.current = false;
      currentSeq.current += 1;
      currentRef.current = session;
      setCurrent({ status: "ready", session, error: null });
      setSelectedSessionId(session.id);
      setAction({ pending: null, error: null, cameraUnavailable: false });
      setDetailRefreshKey((value) => value + 1);
      setSummariesTick((value) => value + 1);
      await Promise.allSettled([refreshSessions({ silent: true }), refreshHealth()]);
    } catch (error) {
      actionInFlight.current = false;
      if (error instanceof ApiError && error.status === 409) {
        await loadCurrent({ force: true, silent: true });
        await Promise.allSettled([refreshSessions({ silent: true }), refreshHealth()]);
        setDetailRefreshKey((value) => value + 1);
        setAction({
          pending: null,
          cameraUnavailable: false,
          error: {
            tone: "info",
            title: "Session already active",
            message:
              "A monitoring session is already running on the backend. The dashboard loaded the active session instead.",
          },
        });
      } else {
        const unavailable = error instanceof ApiError && error.status === 503;
        const cameraUnavailable =
          unavailable && /camera/i.test(error.message || "");
        setAction({
          pending: null,
          cameraUnavailable,
          error: {
            tone: "danger",
            title: cameraUnavailable ? "Camera unavailable" : "Monitoring could not start",
            message: error?.message || "Unable to start monitoring.",
          },
        });
        refreshHealth();
      }
    }
  }, [loadCurrent, refreshHealth, refreshSessions]);

  const handleStop = useCallback(async () => {
    if (actionInFlight.current) return;
    actionInFlight.current = true;
    currentSeq.current += 1;
    setAction({ pending: "stop", error: null, cameraUnavailable: false });
    try {
      await stopSession();
      actionInFlight.current = false;
      currentSeq.current += 1;
      currentRef.current = null;
      setCurrent({ status: "ready", session: null, error: null });
      setAction({ pending: null, error: null, cameraUnavailable: false });
      setDetailRefreshKey((value) => value + 1);
      setSummariesTick((value) => value + 1);
      await Promise.allSettled([refreshSessions({ silent: true }), refreshHealth()]);
    } catch (error) {
      actionInFlight.current = false;
      if (error instanceof ApiError && error.status === 409) {
        await loadCurrent({ force: true, silent: true });
        await refreshSessions({ silent: true });
        setDetailRefreshKey((value) => value + 1);
        setAction({
          pending: null,
          cameraUnavailable: false,
          error: {
            tone: "info",
            title: "No active session",
            message:
              "No active monitoring session was running. The dashboard state was refreshed.",
          },
        });
      } else {
        setAction({
          pending: null,
          cameraUnavailable: false,
          error: {
            tone: "danger",
            title: "Monitoring could not stop",
            message: error?.message || "Unable to stop monitoring.",
          },
        });
        await Promise.allSettled([
          loadCurrent({ force: true, silent: true }),
          refreshSessions({ silent: true }),
        ]);
        refreshHealth();
      }
    }
  }, [loadCurrent, refreshHealth, refreshSessions]);

  const handleRetryBackend = useCallback(async () => {
    const result = await refreshHealth();
    await Promise.allSettled([
      loadCurrent({ force: true, silent: true }),
      refreshSessions({ silent: false }),
    ]);
    if (result.status === "ok") {
      setDetailRefreshKey((value) => value + 1);
    }
  }, [loadCurrent, refreshHealth, refreshSessions]);

  const handleRefreshHistory = useCallback(() => {
    setSummariesTick((value) => value + 1);
    refreshSessions({ silent: false });
    refreshHealth();
  }, [refreshHealth, refreshSessions]);

  const handleRetryAnalytics = useCallback(() => {
    setDetailRefreshKey((value) => value + 1);
  }, []);

  const handleSelectSession = useCallback((sessionId) => {
    setSelectedSessionId(sessionId);
  }, []);

  const displaySessions = useMemo(() => {
    const list = sessionsState.items;
    const active = current.session;
    if (!active) return list;
    const index = list.findIndex((item) => item.id === active.id);
    if (index === -1) return [active, ...list];
    const existing = list[index];
    if (existing.status === active.status && existing.ended_at === active.ended_at) {
      return list;
    }
    return list.map((item, itemIndex) => (itemIndex === index ? active : item));
  }, [current.session, sessionsState.items]);

  const summaryRefreshKey = `${summariesTick}:${detailRefreshKey}`;
  const summaries = useSessionSummaries(displaySessions, summaryRefreshKey);

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <DashboardHeader health={health} />
      <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 sm:px-6 lg:px-8 lg:py-7">
        <div className="grid grid-cols-1 gap-4 lg:gap-5 xl:grid-cols-12">
          <div className="min-w-0 xl:col-span-8">
            <LiveMonitoring
              health={health}
              connection={connection}
              current={current}
              preview={preview}
              livePayload={livePayload}
              action={action}
              onStart={handleStart}
              onStop={handleStop}
              onRetryBackend={handleRetryBackend}
            />
          </div>
          <div className="min-w-0 xl:col-span-4">
            <ActivityOverview
              activeSession={activeSession}
              livePayload={livePayload}
              connection={connection}
            />
          </div>
          <div className="min-w-0 xl:col-span-8">
            <ActivityAnalytics
              sessions={displaySessions}
              selectedSessionId={selectedSessionId}
              onSelectSession={handleSelectSession}
              activeSessionId={activeSessionId}
              sessionsLoading={
                sessionsState.status === "loading" && displaySessions.length === 0
              }
              detailRefreshKey={detailRefreshKey}
              onRetry={handleRetryAnalytics}
            />
          </div>
          <div className="min-w-0 xl:col-span-4">
            <SessionHistory
              sessions={displaySessions}
              summaries={summaries}
              status={sessionsState.status}
              error={sessionsState.error}
              selectedSessionId={selectedSessionId}
              activeSessionId={activeSessionId}
              hasMore={sessionsState.hasMore}
              loadingMore={sessionsState.loadingMore}
              onSelectSession={handleSelectSession}
              onRefresh={handleRefreshHistory}
              onLoadMore={loadMoreSessions}
            />
          </div>
          <div className="min-w-0 xl:col-span-12">
            <InsightsPanel
              selectedSessionId={selectedSessionId}
              activeSessionId={activeSessionId}
              detailRefreshKey={detailRefreshKey}
            />
          </div>
        </div>
      </main>
      <footer className="border-t border-border/70">
        <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-1 px-4 py-4 text-[11px] text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <p>Smart Attend · Phase 4 monitoring dashboard · local prototype</p>
          <p>
            Posture and movement observations from the CV pipeline — not attention, identity,
            or learning-quality data.
          </p>
        </div>
      </footer>
    </div>
  );
}
