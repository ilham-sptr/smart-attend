"use client";

import { useEffect, useState } from "react";
import { fetchSessionAnalytics } from "@/lib/api";

const CONCURRENCY = 4;

export function useSessionSummaries(sessions, refreshKey = 0) {
  const [summaries, setSummaries] = useState({});

  useEffect(() => {
    if (!sessions.length) {
      setSummaries({});
      return undefined;
    }

    let cancelled = false;
    let cursor = 0;

    async function worker() {
      while (!cancelled && cursor < sessions.length) {
        const session = sessions[cursor];
        cursor += 1;
        try {
          const data = await fetchSessionAnalytics(session.id);
          if (cancelled) return;
          setSummaries((previous) => ({
            ...previous,
            [session.id]: {
              status: "ready",
              summary: data.summary,
              error: null,
            },
          }));
        } catch (error) {
          if (cancelled) return;
          setSummaries((previous) => {
            const existing = previous[session.id];
            if (existing?.summary) {
              return {
                ...previous,
                [session.id]: {
                  ...existing,
                  stale: true,
                  error: error.message,
                },
              };
            }
            return {
              ...previous,
              [session.id]: {
                status: "error",
                summary: null,
                error: error.message,
              },
            };
          });
        }
      }
    }

    const workers = Array.from(
      { length: Math.min(CONCURRENCY, sessions.length) },
      () => worker(),
    );
    Promise.allSettled(workers);

    return () => {
      cancelled = true;
    };
  }, [sessions, refreshKey]);

  return summaries;
}
