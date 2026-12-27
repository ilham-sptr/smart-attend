import {
  AlertTriangle,
  CircleDot,
  LoaderCircle,
  Play,
  Radio,
  RefreshCw,
  Square,
  Wifi,
  WifiOff,
} from "lucide-react";
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ACTIVITIES } from "@/lib/constants";
import { formatDateTimeLong, shortSessionId } from "@/lib/format";
import { cn } from "@/lib/utils";
import { PreviewStage } from "./preview-stage";
import { StatusPill } from "./status-pill";

function backendPill(health) {
  if (health.status === "ok") {
    return (
      <StatusPill tone="ok" icon={Wifi} title="FastAPI health check passed">
        Backend online
      </StatusPill>
    );
  }
  if (health.status === "offline") {
    return (
      <StatusPill
        tone="danger"
        icon={WifiOff}
        title={health.error?.message || "FastAPI backend is unreachable"}
      >
        Backend offline
      </StatusPill>
    );
  }
  return (
    <StatusPill tone="info" icon={LoaderCircle} spin title="Waiting for health check">
      Checking backend
    </StatusPill>
  );
}

function socketPill(connection) {
  if (connection.status === "connected") {
    return (
      <StatusPill tone="ok" icon={Radio} title="WebSocket /ws/monitoring is streaming detection updates">
        WebSocket connected
      </StatusPill>
    );
  }
  if (connection.status === "connecting") {
    return (
      <StatusPill tone="info" icon={LoaderCircle} spin title="Opening WebSocket /ws/monitoring">
        WebSocket connecting
      </StatusPill>
    );
  }
  if (connection.status === "reconnecting") {
    return (
      <StatusPill
        tone="warn"
        icon={LoaderCircle}
        spin
        title={connection.error || "WebSocket connection lost"}
      >
        WebSocket reconnecting · attempt {connection.reconnectAttempt}
      </StatusPill>
    );
  }
  return (
    <StatusPill tone="danger" icon={WifiOff} title={connection.error || "WebSocket is disconnected"}>
      WebSocket disconnected
    </StatusPill>
  );
}

export function LiveMonitoring({
  health,
  connection,
  current,
  preview,
  livePayload,
  action,
  onStart,
  onStop,
  onRetryBackend,
}) {
  const backendOnline = health.status === "ok";
  const session = current.session;
  const pending = action.pending;
  const actionError = action.error;

  return (
    <section
      aria-labelledby="live-monitoring-heading"
      className="rounded-xl border border-border bg-card"
    >
      <div className="flex flex-col gap-4 border-b border-border px-4 py-4 sm:flex-row sm:items-start sm:justify-between sm:px-5">
        <div>
          <h2
            id="live-monitoring-heading"
            className="text-base font-semibold tracking-tight text-foreground"
          >
            Live monitoring
          </h2>
          <p className="mt-1 max-w-[62ch] text-xs leading-relaxed text-muted-foreground">
            Camera frames are captured and processed by the Python backend. The browser only
            receives preview frames and detection updates from that single camera source.
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Button
            type="button"
            size="lg"
            onClick={onStart}
            disabled={
              !backendOnline ||
              current.status === "loading" ||
              Boolean(session) ||
              Boolean(pending)
            }
            className="h-9 rounded-lg bg-emerald-400 px-3.5 text-emerald-950 hover:bg-emerald-300 disabled:bg-emerald-400/30 disabled:text-emerald-950/70"
          >
            {pending === "start" ? (
              <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <Play className="size-4" aria-hidden="true" />
            )}
            {pending === "start" ? "Starting…" : "Start monitoring"}
          </Button>
          <Button
            type="button"
            size="lg"
            variant="destructive"
            onClick={onStop}
            disabled={!session || Boolean(pending)}
            className="h-9 rounded-lg border border-red-400/25 px-3.5"
          >
            {pending === "stop" ? (
              <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <Square className="size-3.5 fill-current" aria-hidden="true" />
            )}
            {pending === "stop" ? "Stopping…" : "Stop monitoring"}
          </Button>
        </div>
      </div>

      <div className="space-y-4 px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          {backendPill(health)}
          {socketPill(connection)}
          <span className="inline-flex h-7 items-center gap-1.5 rounded-full border border-border bg-background/40 px-2.5 text-xs text-muted-foreground">
            <CircleDot
              className={cn("size-3.5", session ? "text-sky-300" : "text-slate-500")}
              aria-hidden="true"
            />
            {session ? (
              <>
                Session
                <span
                  className="font-mono text-foreground"
                  title={`Session ${session.id}`}
                >
                  {shortSessionId(session.id)}
                </span>
                <span className="text-emerald-300">· live</span>
              </>
            ) : (
              "No active session"
            )}
          </span>
        </div>

        {health.status === "offline" ? (
          <Alert
            variant="destructive"
            className="border border-red-500/25 bg-red-500/[0.06] px-3 py-2.5"
          >
            <WifiOff className="size-4" aria-hidden="true" />
            <AlertTitle>Backend unreachable</AlertTitle>
            <AlertDescription className="text-red-200/80">
              {health.error?.message ||
                "Cannot reach the FastAPI backend. Start or restart the backend server."}{" "}
              Retrying automatically every 5 seconds.
            </AlertDescription>
            <AlertAction>
              <Button
                type="button"
                size="xs"
                variant="outline"
                onClick={onRetryBackend}
                className="h-7 border-red-400/30 bg-transparent text-red-100 hover:bg-red-500/10 hover:text-red-50"
              >
                <RefreshCw className="size-3" aria-hidden="true" />
                Retry now
              </Button>
            </AlertAction>
          </Alert>
        ) : null}

        {actionError ? (
          <Alert
            variant={actionError.tone === "danger" ? "destructive" : "default"}
            className={cn(
              "border px-3 py-2.5",
              actionError.tone === "danger"
                ? "border-red-500/25 bg-red-500/[0.06]"
                : actionError.tone === "warning"
                  ? "border-amber-400/25 bg-amber-400/[0.06]"
                  : "border-sky-400/25 bg-sky-400/[0.06]",
            )}
          >
            <AlertTriangle
              className={cn(
                "size-4",
                actionError.tone === "danger"
                  ? "text-red-300"
                  : actionError.tone === "warning"
                    ? "text-amber-300"
                    : "text-sky-300",
              )}
              aria-hidden="true"
            />
            <AlertTitle
              className={
                actionError.tone === "danger"
                  ? "text-red-100"
                  : actionError.tone === "warning"
                    ? "text-amber-100"
                    : "text-sky-100"
              }
            >
              {actionError.title || "Monitoring request failed"}
            </AlertTitle>
            <AlertDescription
              className={
                actionError.tone === "danger"
                  ? "text-red-200/80"
                  : actionError.tone === "warning"
                    ? "text-amber-100/80"
                    : "text-sky-100/80"
              }
            >
              {actionError.message}
            </AlertDescription>
          </Alert>
        ) : null}

        <PreviewStage
          activeSession={session}
          starting={pending === "start"}
          sessionLoading={current.status === "loading"}
          sessionError={current.status === "error"}
          preview={preview}
          livePayload={livePayload}
          connection={connection}
          backendStatus={health.status}
          cameraUnavailable={action.cameraUnavailable}
        />

        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
            {ACTIVITIES.map((activity) => (
              <span
                key={activity.key}
                className="inline-flex items-center gap-1.5 text-xs text-muted-foreground"
                title={activity.description}
              >
                <span
                  className="size-2 rounded-full"
                  style={{ backgroundColor: activity.color }}
                  aria-hidden="true"
                />
                {activity.label}
              </span>
            ))}
          </div>
          <p className="text-[11px] text-muted-foreground">
            Temporary tracking ID · no identity or raw video stored
          </p>
        </div>

        {session ? (
          <p className="text-[11px] text-muted-foreground">
            Started {formatDateTimeLong(session.started_at)} · camera source{" "}
            <span className="font-mono text-foreground/80">{session.camera_source}</span>
          </p>
        ) : null}
      </div>
    </section>
  );
}
