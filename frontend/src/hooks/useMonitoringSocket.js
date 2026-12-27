"use client";

import { useEffect, useRef, useState } from "react";
import { WS_URL } from "@/lib/api";

const INITIAL_CONNECTION = {
  status: "connecting",
  lastConnectedAt: null,
  lastMessageAt: null,
  reconnectAttempt: 0,
  error: null,
};

export function useMonitoringSocket() {
  const [connection, setConnection] = useState(INITIAL_CONNECTION);
  const [payload, setPayload] = useState(null);
  const seenKeysRef = useRef(new Set());

  useEffect(() => {
    let disposed = false;
    let socket = null;
    let retryTimer = null;
    let attempt = 0;

    const scheduleReconnect = () => {
      if (disposed) return;
      const delay = Math.min(1000 * 2 ** Math.min(attempt, 4), 10000);
      attempt += 1;
      const offline = typeof navigator !== "undefined" && navigator.onLine === false;
      setConnection((previous) => ({
        ...previous,
        status: offline ? "disconnected" : "reconnecting",
        reconnectAttempt: attempt,
        error: offline ? "Browser is offline" : "WebSocket disconnected",
      }));
      retryTimer = setTimeout(connect, delay);
    };

    const connect = () => {
      if (disposed) return;
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      if (typeof navigator !== "undefined" && navigator.onLine === false) {
        setConnection((previous) => ({
          ...previous,
          status: "disconnected",
          error: "Browser is offline",
        }));
        retryTimer = setTimeout(connect, 2000);
        return;
      }

      setConnection((previous) => ({
        ...previous,
        status: attempt === 0 ? "connecting" : "reconnecting",
        error: null,
      }));

      let nextSocket;
      try {
        nextSocket = new WebSocket(WS_URL);
      } catch {
        scheduleReconnect();
        return;
      }
      socket = nextSocket;

      nextSocket.onopen = () => {
        if (disposed || socket !== nextSocket) return;
        attempt = 0;
        setConnection((previous) => ({
          ...previous,
          status: "connected",
          reconnectAttempt: 0,
          error: null,
          lastConnectedAt: new Date().toISOString(),
        }));
      };

      nextSocket.onmessage = (event) => {
        if (disposed || socket !== nextSocket) return;
        let data;
        try {
          data = JSON.parse(event.data);
        } catch {
          return;
        }
        if (
          !data ||
          data.type !== "detection_update" ||
          typeof data.session_id !== "string" ||
          !Array.isArray(data.detections)
        ) {
          return;
        }
        const eventKey = `${data.session_id}|${data.timestamp}`;
        if (seenKeysRef.current.has(eventKey)) return;
        seenKeysRef.current.add(eventKey);
        if (seenKeysRef.current.size > 240) {
          const oldest = seenKeysRef.current.values().next().value;
          seenKeysRef.current.delete(oldest);
        }
        setPayload(data);
        setConnection((previous) => ({
          ...previous,
          status: "connected",
          lastMessageAt: new Date().toISOString(),
          error: null,
        }));
      };

      nextSocket.onerror = () => {
        if (disposed || socket !== nextSocket) return;
        setConnection((previous) => ({
          ...previous,
          error: "WebSocket connection error",
        }));
      };

      nextSocket.onclose = () => {
        if (disposed || socket !== nextSocket) return;
        socket = null;
        scheduleReconnect();
      };
    };

    const handleOnline = () => {
      if (disposed) return;
      attempt = 0;
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      if (
        !socket ||
        socket.readyState === WebSocket.CLOSED ||
        socket.readyState === WebSocket.CLOSING
      ) {
        connect();
      }
    };

    const handleOffline = () => {
      if (disposed) return;
      setConnection((previous) => ({
        ...previous,
        status: "disconnected",
        error: "Browser is offline",
      }));
    };

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    connect();

    return () => {
      disposed = true;
      if (retryTimer) clearTimeout(retryTimer);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      if (socket) {
        socket.onopen = null;
        socket.onmessage = null;
        socket.onerror = null;
        socket.onclose = null;
        socket.close();
      }
    };
  }, []);

  return { connection, payload };
}
