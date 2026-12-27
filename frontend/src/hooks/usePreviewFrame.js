"use client";

import { useEffect, useState } from "react";
import { fetchPreviewFrame } from "@/lib/api";
import { PREVIEW_POLL_INTERVAL_MS } from "@/lib/constants";

const IDLE_STATE = {
  url: null,
  status: "idle",
  error: null,
  updatedAt: null,
};

const WAITING_STATE = {
  url: null,
  status: "waiting",
  error: null,
  updatedAt: null,
};

export function usePreviewFrame(active) {
  const [state, setState] = useState(IDLE_STATE);
  const [previousActive, setPreviousActive] = useState(active);

  if (active !== previousActive) {
    setPreviousActive(active);
    setState(active ? WAITING_STATE : IDLE_STATE);
  }

  useEffect(() => {
    if (!active) return undefined;

    let cancelled = false;
    let timer = null;
    let controller = null;
    let currentUrl = null;
    let hasFrame = false;

    const revoke = (url) => {
      if (url) URL.revokeObjectURL(url);
    };

    const schedule = (delay) => {
      if (cancelled) return;
      timer = setTimeout(load, delay);
    };

    const load = async () => {
      if (cancelled) return;
      controller = new AbortController();
      let nextDelay = PREVIEW_POLL_INTERVAL_MS;
      try {
        const response = await fetchPreviewFrame({ signal: controller.signal });
        if (cancelled) return;
        if (response.status === 404) {
          if (hasFrame) {
            setState((previous) => ({
              ...previous,
              status: "stale",
              error: "Preview frame is not available right now.",
            }));
          } else {
            setState((previous) => ({
              ...previous,
              status: "waiting",
              error: null,
            }));
          }
          schedule(nextDelay);
          return;
        }
        if (!response.ok) {
          throw new Error(`Preview request failed with HTTP ${response.status}`);
        }
        const blob = await response.blob();
        if (cancelled) return;
        if (!blob.size) throw new Error("Preview frame was empty");
        const nextUrl = URL.createObjectURL(blob);
        if (cancelled) {
          revoke(nextUrl);
          return;
        }
        const previousUrl = currentUrl;
        currentUrl = nextUrl;
        hasFrame = true;
        setState({
          url: nextUrl,
          status: "ready",
          error: null,
          updatedAt: response.headers.get("X-Preview-Timestamp") || new Date().toISOString(),
        });
        if (previousUrl) {
          setTimeout(() => revoke(previousUrl), 1000);
        }
      } catch (error) {
        if (cancelled || error?.name === "AbortError") return;
        nextDelay = 900;
        setState((previous) => ({
          ...previous,
          status: hasFrame ? "stale" : "error",
          error: hasFrame
            ? "Preview stream interrupted. Retrying…"
            : "Camera preview is unavailable. Retrying…",
        }));
      } finally {
        schedule(nextDelay);
      }
    };

    load();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      if (controller) controller.abort();
      revoke(currentUrl);
    };
  }, [active]);

  return active ? state : IDLE_STATE;
}
