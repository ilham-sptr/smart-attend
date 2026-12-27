"use client";

import dynamic from "next/dynamic";
import {
  AlertTriangle,
  BarChart3,
  Database,
  LoaderCircle,
  RefreshCw,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useSessionAnalytics } from "@/hooks/useSessionAnalytics";
import { formatAverage, formatDateTime, formatDuration, formatNumber, shortSessionId } from "@/lib/format";
import { ActivityDistributionSkeleton, AnalyticsChartsSkeleton } from "./analytics-skeleton";

const AnalyticsCharts = dynamic(
  () => import("./analytics-charts").then((module) => module.AnalyticsCharts),
  {
    ssr: false,
    loading: () => <AnalyticsChartsSkeleton />,
  },
);

function SummaryStrip({ summary }) {
  const items = [
    { label: "Snapshots", value: formatNumber(summary.snapshot_count) },
    { label: "Duration", value: formatDuration(summary.duration_seconds) },
    { label: "Average people", value: formatAverage(summary.average_people_count) },
    { label: "Person observations", value: formatNumber(summary.total_person_observations) },
  ];
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-4">
      {items.map((item) => (
        <div key={item.label} className="bg-[#0d151f] px-3 py-2.5">
          <dt className="text-[10px] font-medium tracking-wide text-muted-foreground uppercase">
            {item.label}
          </dt>
          <dd className="mt-1 font-mono text-lg leading-none font-semibold text-foreground tabular-nums">
            {item.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function AnalyticsLoading() {
  return (
    <div className="space-y-4" aria-live="polite">
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <div key={index} className="space-y-2 bg-[#0d151f] px-3 py-2.5">
            <Skeleton className="h-2.5 w-20 bg-muted" />
            <Skeleton className="h-5 w-14 bg-muted" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(250px,0.85fr)_minmax(0,1.7fr)]">
        <div className="space-y-3">
          <Skeleton className="h-4 w-36 bg-muted" />
          <Skeleton className="mx-auto h-[190px] w-[190px] rounded-full bg-muted" />
          <ActivityDistributionSkeleton />
        </div>
        <div className="space-y-3">
          <Skeleton className="h-4 w-32 bg-muted" />
          <Skeleton className="h-[250px] w-full bg-muted" />
        </div>
      </div>
    </div>
  );
}

export function ActivityAnalytics({
  sessions,
  selectedSessionId,
  onSelectSession,
  activeSessionId,
  sessionsLoading,
  detailRefreshKey,
  onRetry,
}) {
  const poll = Boolean(selectedSessionId && selectedSessionId === activeSessionId);
  const analyticsState = useSessionAnalytics(selectedSessionId, {
    poll,
    refreshKey: detailRefreshKey,
  });
  const data = analyticsState.data;
  const selectValue = selectedSessionId || undefined;
  const isSelectedLive = Boolean(selectedSessionId && selectedSessionId === activeSessionId);

  return (
    <section
      id="activity-analytics"
      aria-labelledby="activity-analytics-heading"
      className="rounded-xl border border-border bg-card"
    >
      <div className="flex flex-col gap-4 border-b border-border px-4 py-4 sm:px-5 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h2
            id="activity-analytics-heading"
            className="text-base font-semibold tracking-tight text-foreground"
          >
            Activity analytics
          </h2>
          <p className="mt-1 max-w-[64ch] text-xs leading-relaxed text-muted-foreground">
            Aggregated from activity snapshots stored by the backend every 5 seconds. Filter a
            session to inspect its distribution and trend.
          </p>
        </div>
        <div className="flex w-full flex-col gap-1.5 lg:w-[340px] lg:shrink-0">
          <label
            htmlFor="analytics-session-select"
            className="text-[10px] font-medium tracking-wide text-muted-foreground uppercase"
          >
            Session filter
          </label>
          <Select
            value={selectValue}
            onValueChange={onSelectSession}
            disabled={!sessions.length}
          >
            <SelectTrigger
              id="analytics-session-select"
              aria-label="Filter analytics by session"
              className="h-9 w-full min-w-0 border-border bg-background/40 text-xs"
            >
              <SelectValue
                placeholder={sessionsLoading ? "Loading sessions…" : "No sessions yet"}
              />
            </SelectTrigger>
            <SelectContent className="max-h-[320px]">
              {sessions.map((item) => (
                <SelectItem key={item.id} value={item.id} className="text-xs">
                  <span className="font-mono">Session {shortSessionId(item.id)}</span>
                  <span className="text-muted-foreground">
                    · {formatDateTime(item.started_at)}
                    {item.id === activeSessionId ? " · Live" : ""}
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="px-4 py-4 sm:px-5">
        {!selectedSessionId ? (
          sessionsLoading ? (
            <AnalyticsLoading />
          ) : (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <div className="mb-3 flex size-11 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
                <BarChart3 className="size-5" aria-hidden="true" />
              </div>
              <p className="text-sm font-medium text-foreground">No sessions to analyze</p>
              <p className="mt-1 max-w-[40ch] text-xs leading-relaxed text-muted-foreground">
                Start monitoring to create a session. Charts will use persisted snapshot
                analytics from the backend, never placeholder data.
              </p>
            </div>
          )
        ) : analyticsState.status === "loading" ? (
          <AnalyticsLoading />
        ) : analyticsState.status === "error" ? (
          <Alert
            variant="destructive"
            className="border border-red-500/25 bg-red-500/[0.06] px-3 py-3"
          >
            <AlertTriangle className="size-4" aria-hidden="true" />
            <AlertTitle>Analytics could not be loaded</AlertTitle>
            <AlertDescription className="text-red-200/80">
              {analyticsState.error?.message || "The analytics request failed."}
            </AlertDescription>
            {onRetry ? (
              <div className="col-start-2 mt-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={onRetry}
                  className="h-7 border-red-400/30 bg-transparent text-xs text-red-100 hover:bg-red-500/10 hover:text-red-50"
                >
                  <RefreshCw className="size-3" aria-hidden="true" />
                  Retry
                </Button>
              </div>
            ) : null}
          </Alert>
        ) : data ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-foreground">
                  Session{" "}
                  <span className="font-mono">{shortSessionId(data.session_id)}</span>
                  {isSelectedLive ? (
                    <span className="ml-2 text-xs font-normal text-emerald-300">Live</span>
                  ) : null}
                </p>
                <p className="mt-0.5 text-[11px] text-muted-foreground">
                  {formatDateTime(data.session.started_at)} →{" "}
                  {data.session.ended_at ? formatDateTime(data.session.ended_at) : "in progress"}
                </p>
              </div>
              {poll || analyticsState.refreshing ? (
                <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <LoaderCircle className="size-3 animate-spin" aria-hidden="true" />
                  {analyticsState.refreshing ? "Refreshing…" : "Updates every 5 s while live"}
                </span>
              ) : null}
            </div>

            {analyticsState.error ? (
              <div className="flex items-start gap-2 rounded-lg border border-amber-400/25 bg-amber-400/[0.06] px-3 py-2 text-[11px] leading-relaxed text-amber-100/90">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-300" aria-hidden="true" />
                Latest refresh failed: {analyticsState.error.message} Showing the last loaded
                analytics.
              </div>
            ) : null}

            <SummaryStrip summary={data.summary} />

            {data.summary.snapshot_count === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-background/20 px-4 py-10 text-center">
                <div className="mb-3 flex size-10 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
                  <Database className="size-4" aria-hidden="true" />
                </div>
                <p className="text-sm font-medium text-foreground">No snapshots stored yet</p>
                <p className="mt-1 max-w-[52ch] text-xs leading-relaxed text-muted-foreground">
                  {isSelectedLive
                    ? "Snapshots are written every 5 seconds while monitoring runs. Charts will populate after the first snapshot is persisted."
                    : "This session ended before the first 5-second snapshot, so no distribution or trend was recorded."}
                </p>
              </div>
            ) : (
              <AnalyticsCharts data={data} />
            )}

            <p className="text-[11px] leading-relaxed text-muted-foreground">
              Snapshot totals count per-snapshot person observations, not unique people across
              the session. These labels describe posture and movement only and are not an
              attention or learning-quality measure.
            </p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
