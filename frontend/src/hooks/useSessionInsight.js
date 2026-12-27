"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchSessionInsight, generateSessionInsight } from "@/lib/api";
import { ANALYTICS_POLL_INTERVAL_MS } from "@/lib/constants";

const IDLE_STATE = { status: "idle", data: null, error: null, refreshing: false };
const IDLE_ACTION = { pending: false, error: null };

export function useSessionInsight(sessionId, { poll = false, refreshKey = 0 } = {}) {
  const [state, setState] = useState(IDLE_STATE);
  const [action, setAction] = useState(IDLE_ACTION);
  const requestVersion = useRef(0);
  const sessionRef = useRef(sessionId);

  sessionRef.current = sessionId;

  useEffect(() => {
    requestVersion.current += 1;
    setAction(IDLE_ACTION);

    if (!sessionId) {
      setState(IDLE_STATE);
      return undefined;
    }

    let cancelled = false;
    let timer = null;
    let controller = null;
    let hasData = false;

    const load = async () => {
      if (cancelled) return;
      const version = requestVersion.current;
      controller = new AbortController();
      setState((previous) => {
        const sameSession = previous.data?.session_id === sessionId;
        hasData = sameSession;
        if (sameSession) {
          return { ...previous, status: "ready", refreshing: true, error: null };
        }
        return { status: "loading", data: null, error: null, refreshing: false };
      });

      try {
        const data = await fetchSessionInsight(sessionId, { signal: controller.signal });
        if (cancelled || version !== requestVersion.current) return;
        hasData = true;
        setState({ status: "ready", data, error: null, refreshing: false });
      } catch (error) {
        if (cancelled || error?.name === "AbortError") return;
        if (version !== requestVersion.current) return;
        setState((previous) => {
          if (hasData) {
            return { ...previous, status: "ready", refreshing: false, error };
          }
          return { status: "error", data: null, error, refreshing: false };
        });
      } finally {
        if (!cancelled && poll) {
          timer = setTimeout(load, ANALYTICS_POLL_INTERVAL_MS);
        }
      }
    };

    load();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      if (controller) controller.abort();
    };
  }, [sessionId, poll, refreshKey]);

  const generate = useCallback(async () => {
    const targetSessionId = sessionId;
    if (!targetSessionId) return;
    const version = ++requestVersion.current;
    setAction({ pending: true, error: null });
    try {
      const data = await generateSessionInsight(targetSessionId);
      if (sessionRef.current !== targetSessionId || version !== requestVersion.current) {
        return;
      }
      requestVersion.current += 1;
      setState({ status: "ready", data, error: null, refreshing: false });
      setAction({ pending: false, error: null });
    } catch (error) {
      if (sessionRef.current !== targetSessionId || version !== requestVersion.current) {
        return;
      }
      setAction({ pending: false, error });
    }
  }, [sessionId]);

  if (!sessionId) {
    return { ...IDLE_STATE, generating: false, generateError: null, generate };
  }

  return {
    ...state,
    generating: action.pending,
    generateError: action.error,
    generate,
  };
}
