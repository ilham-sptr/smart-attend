"use client";

import { useEffect, useState } from "react";
import { fetchSessionAnalytics } from "@/lib/api";
import { ANALYTICS_POLL_INTERVAL_MS } from "@/lib/constants";

const IDLE_STATE = {
  status: "idle",
  data: null,
  error: null,
  refreshing: false,
};

export function useSessionAnalytics(sessionId, { poll = false, refreshKey = 0 } = {}) {
  const [state, setState] = useState(IDLE_STATE);

  useEffect(() => {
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
      controller = new AbortController();
      setState((previous) => {
        const sameSession = previous.data?.session_id === sessionId;
        hasData = sameSession;
        if (sameSession) {
          return {
            ...previous,
            status: "ready",
            refreshing: true,
            error: null,
          };
        }
        return {
          status: "loading",
          data: null,
          error: null,
          refreshing: false,
        };
      });

      try {
        const data = await fetchSessionAnalytics(sessionId, {
          signal: controller.signal,
        });
        if (cancelled) return;
        hasData = true;
        setState({
          status: "ready",
          data,
          error: null,
          refreshing: false,
        });
      } catch (error) {
        if (cancelled || error?.name === "AbortError") return;
        setState((previous) => {
          if (hasData) {
            return {
              ...previous,
              status: "ready",
              refreshing: false,
              error,
            };
          }
          return {
            status: "error",
            data: null,
            error,
            refreshing: false,
          };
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

  return sessionId ? state : IDLE_STATE;
}
