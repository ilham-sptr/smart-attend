"use client";

import { useState } from "react";
import {
  CameraOff,
  ImageOff,
  LoaderCircle,
  VideoOff,
  WifiOff,
} from "lucide-react";
import { ACTIVITY_BY_KEY } from "@/lib/constants";
import { formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";

function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function DetectionOverlay({ detections, frameSize }) {
  const { width, height } = frameSize;
  if (!width || !height) return null;

  return (
    <div className="pointer-events-none absolute inset-0" aria-hidden="true">
      {detections.map((detection, index) => {
        if (!Array.isArray(detection.bbox) || detection.bbox.length !== 4) return null;
        const meta = ACTIVITY_BY_KEY[detection.activity] || ACTIVITY_BY_KEY.unknown;
        const rawX1 = Number(detection.bbox[0]);
        const rawY1 = Number(detection.bbox[1]);
        const rawX2 = Number(detection.bbox[2]);
        const rawY2 = Number(detection.bbox[3]);
        if (![rawX1, rawY1, rawX2, rawY2].every(Number.isFinite)) return null;

        const x1 = clamp(Math.min(rawX1, rawX2), 0, width);
        const y1 = clamp(Math.min(rawY1, rawY2), 0, height);
        const x2 = clamp(Math.max(rawX1, rawX2), 0, width);
        const y2 = clamp(Math.max(rawY1, rawY2), 0, height);
        const boxWidth = x2 - x1;
        const boxHeight = y2 - y1;
        if (boxWidth <= 0 || boxHeight <= 0) return null;

        const confidence = Number(detection.confidence);
        const title = `Track ${detection.track_id} · ${meta.label}${
          Number.isFinite(confidence)
            ? ` · activity confidence ${confidence.toFixed(2)}`
            : ""
        }`;

        return (
          <div
            key={`${detection.track_id}-${index}`}
            title={title}
            className="absolute border-2"
            style={{
              left: `${(x1 / width) * 100}%`,
              top: `${(y1 / height) * 100}%`,
              width: `${(boxWidth / width) * 100}%`,
              height: `${(boxHeight / height) * 100}%`,
              borderColor: meta.color,
              backgroundColor: `${meta.color}14`,
              boxShadow: "0 0 0 1px rgba(0, 0, 0, 0.35)",
            }}
          >
            <span
              className="absolute top-0 left-0 max-w-full truncate px-1.5 py-0.5 text-[10px] leading-none font-semibold whitespace-nowrap sm:text-[11px]"
              style={{ backgroundColor: meta.color, color: "#061018" }}
            >
              ID {detection.track_id} · {meta.label}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function StageMessage({ icon: Icon, title, detail, spinning = false, tone = "neutral" }) {
  const toneClasses =
    tone === "danger"
      ? "border-red-400/25 bg-red-500/[0.06] text-red-200"
      : tone === "warn"
        ? "border-amber-400/25 bg-amber-400/[0.06] text-amber-200"
        : "border-border bg-card/70 text-muted-foreground";
  return (
    <div className="flex w-full flex-col items-center justify-center px-6 py-14 text-center">
      <div
        className={cn(
          "mb-4 flex size-12 items-center justify-center rounded-xl border",
          toneClasses,
        )}
      >
        <Icon className={cn("size-5", spinning && "animate-spin")} aria-hidden="true" />
      </div>
      <p className="text-sm font-medium text-foreground">{title}</p>
      {detail ? (
        <p className="mt-1.5 max-w-[42ch] text-xs leading-relaxed text-muted-foreground">
          {detail}
        </p>
      ) : null}
    </div>
  );
}

export function PreviewStage({
  activeSession,
  starting = false,
  sessionLoading,
  sessionError,
  preview,
  livePayload,
  connection,
  backendStatus,
  cameraUnavailable,
}) {
  const [frameSize, setFrameSize] = useState(null);
  const backendOnline = backendStatus === "ok";
  const active = Boolean(activeSession);
  const payloadMatches = Boolean(
    activeSession && livePayload && livePayload.session_id === activeSession.id,
  );
  const detections = payloadMatches ? livePayload.detections : [];
  const wsConnected = connection.status === "connected";
  const hasPreviewImage = active && Boolean(preview.url);
  const previewStale = hasPreviewImage && preview.status === "stale";

  let fallback = null;
  if (!active) {
    if (sessionLoading) {
      fallback = (
        <StageMessage
          icon={LoaderCircle}
          spinning
          title="Checking for an active session"
          detail="Loading the current monitoring state from the backend."
        />
      );
    } else if (sessionError && backendOnline) {
      fallback = (
        <StageMessage
          icon={ImageOff}
          tone="warn"
          title="Session state unavailable"
          detail="The backend is reachable, but the current session could not be loaded. Use Retry now to refresh."
        />
      );
    } else if (cameraUnavailable) {
      fallback = (
        <StageMessage
          icon={CameraOff}
          tone="danger"
          title="Camera unavailable"
          detail="The backend could not open the camera source. Check the webcam connection and try starting again."
        />
      );
    } else if (backendStatus === "checking") {
      fallback = (
        <StageMessage
          icon={LoaderCircle}
          spinning
          title="Connecting to backend"
          detail="Waiting for the FastAPI health check before loading the camera preview."
        />
      );
    } else if (backendStatus === "offline") {
      fallback = (
        <StageMessage
          icon={WifiOff}
          tone="danger"
          title="Backend offline"
          detail="Camera preview and detections are unavailable until the FastAPI backend is reachable."
        />
      );
    } else if (starting) {
      fallback = (
        <StageMessage
          icon={LoaderCircle}
          spinning
          title="Starting monitoring"
          detail="Opening the camera source and initializing the CV pipeline on the backend."
        />
      );
    } else {
      fallback = (
        <StageMessage
          icon={VideoOff}
          title="Monitoring is idle"
          detail="Start monitoring to open the camera on the backend. The browser never opens its own webcam."
        />
      );
    }
  } else if (!hasPreviewImage) {
    if (cameraUnavailable) {
      fallback = (
        <StageMessage
          icon={CameraOff}
          tone="danger"
          title="Camera unavailable"
          detail="The backend could not open the camera source. Check the webcam and try again."
        />
      );
    } else if (!backendOnline) {
      fallback = (
        <StageMessage
          icon={WifiOff}
          tone="danger"
          title="Backend offline"
          detail="The preview frame source is temporarily unreachable. Reconnecting automatically."
        />
      );
    } else if (preview.status === "error") {
      fallback = (
        <StageMessage
          icon={ImageOff}
          tone="warn"
          title="Preview unavailable"
          detail={preview.error || "The camera preview frame could not be loaded. Retrying…"}
        />
      );
    } else {
      fallback = (
        <StageMessage
          icon={LoaderCircle}
          spinning
          title="Waiting for camera preview"
          detail="The backend is processing frames. The preview will appear as soon as the first frame is ready."
        />
      );
    }
  }

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-[#05080c]">
      <div className="relative flex min-h-[280px] items-center justify-center sm:min-h-[360px]">
        {hasPreviewImage ? (
          <div
            className="relative mx-auto w-full max-w-[780px]"
            style={
              frameSize
                ? { aspectRatio: `${frameSize.width} / ${frameSize.height}` }
                : { aspectRatio: "4 / 3" }
            }
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              key={preview.url}
              src={preview.url}
              alt="Camera frame processed by the Smart Attend backend"
              draggable={false}
              className="absolute inset-0 h-full w-full object-contain select-none"
              onLoad={(event) => {
                const width = event.currentTarget.naturalWidth;
                const height = event.currentTarget.naturalHeight;
                if (!width || !height) return;
                setFrameSize((previous) =>
                  previous && previous.width === width && previous.height === height
                    ? previous
                    : { width, height },
                );
              }}
            />
            {frameSize ? (
              <DetectionOverlay detections={detections} frameSize={frameSize} />
            ) : null}

            {active ? (
              <div className="pointer-events-none absolute inset-x-0 bottom-0 flex flex-wrap items-end justify-between gap-2 p-2.5">
                <span className="rounded-md border border-white/10 bg-black/70 px-2 py-1 font-mono text-[11px] text-slate-200">
                  Preview frame · {formatTime(preview.updatedAt)}
                </span>
                {payloadMatches && detections.length === 0 ? (
                  <span className="rounded-md border border-white/10 bg-black/70 px-2 py-1 text-[11px] text-slate-200">
                    No people detected in this sample
                  </span>
                ) : null}
              </div>
            ) : null}

            {active && !wsConnected ? (
              <div className="pointer-events-none absolute top-2.5 left-2.5 flex items-center gap-1.5 rounded-md border border-amber-400/30 bg-amber-950/85 px-2 py-1 text-[11px] text-amber-200">
                <WifiOff className="size-3.5 shrink-0" aria-hidden="true" />
                Detection stream reconnecting — showing last received update
              </div>
            ) : active && !payloadMatches ? (
              <div className="pointer-events-none absolute top-2.5 left-2.5 flex items-center gap-1.5 rounded-md border border-sky-400/25 bg-slate-950/85 px-2 py-1 text-[11px] text-sky-200">
                <LoaderCircle className="size-3.5 shrink-0 animate-spin" aria-hidden="true" />
                Waiting for first detection update
              </div>
            ) : null}

            {previewStale ? (
              <div className="pointer-events-none absolute top-2.5 right-2.5 rounded-md border border-amber-400/30 bg-amber-950/85 px-2 py-1 text-[11px] text-amber-200">
                Preview paused — retrying
              </div>
            ) : null}
          </div>
        ) : (
          <div className="monitor-grid w-full">{fallback}</div>
        )}
      </div>
    </div>
  );
}
