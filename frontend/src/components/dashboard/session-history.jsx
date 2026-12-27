"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Clock,
  History,
  LoaderCircle,
  RefreshCw,
  Timer,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SESSION_STATUS_LABELS } from "@/lib/constants";
import {
  formatAverage,
  formatDateTime,
  formatDuration,
  formatNumber,
  shortSessionId,
} from "@/lib/format";
import { cn } from "@/lib/utils";

function statusBadgeClass(status) {
  if (status === "active") {
    return "border-emerald-400/30 bg-emerald-400/10 text-emerald-200";
  }
  if (status === "error") {
    return "border-red-400/30 bg-red-400/10 text-red-200";
  }
  return "border-border bg-background/40 text-muted-foreground";
}

function SummaryLine({ entry }) {
  if (!entry) {
    return (
      <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <LoaderCircle className="size-3 animate-spin" aria-hidden="true" />
        Loading snapshot summary…
      </span>
    );
  }
  if (entry.status === "error") {
    return (
      <span
        className="inline-flex items-center gap-1.5 text-[11px] text-amber-200/90"
        title={entry.error || "Analytics summary request failed"}
      >
        <AlertTriangle className="size-3" aria-hidden="true" />
        Snapshot summary unavailable
      </span>
    );
  }
  const summary = entry.summary;
  if (!summary) {
    return <span className="text-[11px] text-muted-foreground">Snapshot summary unavailable</span>;
  }
  const snapshots = Number(summary.snapshot_count) || 0;
  const average = formatAverage(summary.average_people_count);
  return (
    <span
      className="text-[11px] text-muted-foreground"
      title={`${formatNumber(summary.total_person_observations)} person observations across ${snapshots} snapshots`}
    >
      <span className="text-foreground/90">{formatNumber(snapshots)}</span>{" "}
      {snapshots === 1 ? "snapshot" : "snapshots"}
      {snapshots > 0 ? (
        <>
          {" "}
          · <span className="text-foreground/90">{average}</span> avg people
        </>
      ) : (
        " · no observations yet"
      )}
      {entry.stale ? <span className="ml-1 text-amber-200/80">(stale)</span> : null}
    </span>
  );
}

function HistorySkeleton() {
  return (
    <div className="space-y-2" aria-hidden="true">
      {Array.from({ length: 3 }).map((_, index) => (
        <div key={index} className="rounded-lg border border-border bg-background/25 p-3">
          <div className="flex items-center justify-between">
            <Skeleton className="h-4 w-40 bg-muted" />
            <Skeleton className="h-4 w-12 bg-muted" />
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Skeleton className="h-8 w-full bg-muted" />
            <Skeleton className="h-8 w-full bg-muted" />
          </div>
          <div className="mt-3 flex justify-between">
            <Skeleton className="h-3 w-20 bg-muted" />
            <Skeleton className="h-3 w-36 bg-muted" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function SessionHistory({
  sessions,
  summaries,
  status,
  error,
  selectedSessionId,
  activeSessionId,
  hasMore,
  loadingMore,
  onSelectSession,
  onRefresh,
  onLoadMore,
}) {
  const [nowMs, setNowMs] = useState(null);
  const hasActive = sessions.some((session) => session.status === "active");

  useEffect(() => {
    if (!hasActive) return undefined;
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [hasActive]);

  const initialLoading = status === "loading" && sessions.length === 0;
  const initialError = status === "error" && sessions.length === 0;

  return (
    <section
      aria-labelledby="session-history-heading"
      className="flex h-full flex-col rounded-xl border border-border bg-card"
    >
      <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-4 sm:px-5">
        <div>
          <h2
            id="session-history-heading"
            className="text-base font-semibold tracking-tight text-foreground"
          >
            Session history
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
            Stored sessions with timing, snapshot summary, and analytics selection.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={onRefresh}
          disabled={status === "loading" || status === "refreshing"}
          aria-label="Refresh session history"
          title="Refresh session history"
          className="size-8 shrink-0 border-border bg-background/40"
        >
          <RefreshCw
            className={cn(
              "size-3.5",
              (status === "loading" || status === "refreshing") && "animate-spin",
            )}
            aria-hidden="true"
          />
        </Button>
      </div>

      <div className="flex flex-1 flex-col px-4 py-4 sm:px-5">
        {initialLoading ? (
          <HistorySkeleton />
        ) : initialError ? (
          <div className="flex flex-col items-center justify-center py-10 text-center">
            <AlertTriangle className="mb-2 size-5 text-red-300" aria-hidden="true" />
            <p className="text-sm font-medium text-foreground">Session history unavailable</p>
            <p className="mt-1 max-w-[34ch] text-xs leading-relaxed text-muted-foreground">
              {error?.message || "The sessions request failed."}
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={onRefresh}
              className="mt-3 h-7 border-border bg-background/40 text-xs"
            >
              <RefreshCw className="size-3" aria-hidden="true" />
              Retry
            </Button>
          </div>
        ) : sessions.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
            <div className="mb-3 flex size-11 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
              <History className="size-5" aria-hidden="true" />
            </div>
            <p className="text-sm font-medium text-foreground">No sessions recorded</p>
            <p className="mt-1 max-w-[34ch] text-xs leading-relaxed text-muted-foreground">
              Start monitoring to create the first session. Finished sessions appear here with
              their persisted snapshot summary.
            </p>
          </div>
        ) : (
          <>
            {error ? (
              <div className="mb-3 flex items-start gap-2 rounded-lg border border-amber-400/25 bg-amber-400/[0.06] px-3 py-2 text-[11px] leading-relaxed text-amber-100/90">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-300" aria-hidden="true" />
                Latest history refresh failed: {error.message} Showing the last loaded list.
              </div>
            ) : null}

            <div className="scrollbar-thin max-h-[540px] space-y-2 overflow-y-auto pr-1">
              {sessions.map((session) => {
                const selected = session.id === selectedSessionId;
                const isActiveRow = session.id === activeSessionId;
                const startMs = Date.parse(session.started_at);
                const endMs = session.ended_at ? Date.parse(session.ended_at) : null;
                let durationSeconds = null;
                if (Number.isFinite(startMs)) {
                  if (endMs !== null && Number.isFinite(endMs)) {
                    durationSeconds = Math.max(0, (endMs - startMs) / 1000);
                  } else if (
                    (isActiveRow || session.status === "active") &&
                    nowMs !== null
                  ) {
                    durationSeconds = Math.max(0, (nowMs - startMs) / 1000);
                  }
                }
                const entry = summaries[session.id];
                const fallbackSummary = entry?.summary;
                if (durationSeconds === null && fallbackSummary) {
                  durationSeconds = fallbackSummary.duration_seconds;
                }

                return (
                  <button
                    key={session.id}
                    type="button"
                    onClick={() => onSelectSession(session.id)}
                    aria-pressed={selected}
                    title={`View analytics for session ${session.id}`}
                    className={cn(
                      "w-full rounded-lg border p-3 text-left transition-colors focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none",
                      selected
                        ? "border-sky-400/50 bg-sky-400/[0.06]"
                        : "border-border bg-background/25 hover:border-slate-500/50 hover:bg-muted/40",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="min-w-0 truncate text-xs font-medium text-foreground">
                        Session{" "}
                        <span className="font-mono">{shortSessionId(session.id)}</span>
                      </span>
                      <Badge
                        variant="outline"
                        className={cn(
                          "h-5 shrink-0 rounded-full px-2 text-[10px] font-medium",
                          statusBadgeClass(session.status),
                        )}
                      >
                        {isActiveRow || session.status === "active"
                          ? SESSION_STATUS_LABELS.active
                          : SESSION_STATUS_LABELS[session.status] || session.status}
                      </Badge>
                    </div>

                    <div className="mt-2.5 grid grid-cols-2 gap-2">
                      <div>
                        <p className="text-[10px] font-medium tracking-wide text-muted-foreground uppercase">
                          Started
                        </p>
                        <p className="mt-0.5 font-mono text-[11px] leading-snug text-foreground/90">
                          {formatDateTime(session.started_at)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-medium tracking-wide text-muted-foreground uppercase">
                          Ended
                        </p>
                        <p className="mt-0.5 font-mono text-[11px] leading-snug text-foreground/90">
                          {session.ended_at ? (
                            formatDateTime(session.ended_at)
                          ) : session.status === "active" ? (
                            <span className="inline-flex items-center gap-1.5 text-emerald-300">
                              <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
                              In progress
                            </span>
                          ) : (
                            "—"
                          )}
                        </p>
                      </div>
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-border/70 pt-2">
                      <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                        <Timer className="size-3" aria-hidden="true" />
                        {formatDuration(durationSeconds)}
                      </span>
                      <SummaryLine entry={entry} />
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="mt-3 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                <Clock className="size-3" aria-hidden="true" />
                {formatNumber(sessions.length)} loaded
              </span>
              {hasMore ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={onLoadMore}
                  disabled={loadingMore}
                  className="h-7 border-border bg-background/30 text-xs"
                >
                  {loadingMore ? (
                    <LoaderCircle className="size-3 animate-spin" aria-hidden="true" />
                  ) : null}
                  {loadingMore ? "Loading…" : "Load more"}
                </Button>
              ) : null}
            </div>
          </>
        )}
      </div>
    </section>
  );
}
