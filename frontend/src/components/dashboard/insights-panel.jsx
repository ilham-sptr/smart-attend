"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Database,
  Lightbulb,
  LoaderCircle,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSessionInsight } from "@/hooks/useSessionInsight";
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  shortSessionId,
} from "@/lib/format";
import { cn } from "@/lib/utils";

const QUALITY_META = {
  insufficient: {
    label: "Insufficient data",
    className: "border-slate-500/40 bg-slate-500/10 text-slate-200",
  },
  low: {
    label: "Low quality",
    className: "border-amber-400/30 bg-amber-400/10 text-amber-200",
  },
  medium: {
    label: "Medium quality",
    className: "border-sky-400/30 bg-sky-400/10 text-sky-200",
  },
  high: {
    label: "High quality",
    className: "border-emerald-400/30 bg-emerald-400/10 text-emerald-200",
  },
};

const SEVERITY_META = {
  low: {
    label: "Low severity",
    className: "border-slate-500/40 bg-slate-500/10 text-slate-200",
  },
  medium: {
    label: "Medium severity",
    className: "border-amber-400/30 bg-amber-400/10 text-amber-200",
  },
  high: {
    label: "High severity",
    className: "border-red-400/30 bg-red-400/10 text-red-200",
  },
};

function InsightSkeleton() {
  return (
    <div className="space-y-4" aria-live="polite" aria-busy="true">
      <div className="flex flex-wrap items-center gap-2">
        <Skeleton className="h-5 w-28 rounded-full bg-muted" />
        <Skeleton className="h-5 w-44 rounded-full bg-muted" />
      </div>
      <div className="space-y-2">
        <Skeleton className="h-4 w-48 bg-muted" />
        <Skeleton className="h-3 w-full max-w-[70ch] bg-muted" />
        <Skeleton className="h-3 w-full max-w-[58ch] bg-muted" />
      </div>
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        {Array.from({ length: 3 }).map((_, index) => (
          <div key={index} className="space-y-2 rounded-lg border border-border bg-background/25 p-3">
            <Skeleton className="h-3 w-28 bg-muted" />
            <Skeleton className="h-3 w-full bg-muted" />
            <Skeleton className="h-3 w-4/5 bg-muted" />
          </div>
        ))}
      </div>
    </div>
  );
}

function InsightBody({ insight }) {
  const severity = SEVERITY_META[insight.severity] || SEVERITY_META.medium;
  const blocks = [
    { label: "Summary", icon: ClipboardList, text: insight.summary },
    { label: "Observed pattern", icon: Lightbulb, text: insight.observed_pattern },
    { label: "Recommendation", icon: CheckCircle2, text: insight.recommendation },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-sm leading-snug font-semibold tracking-tight text-foreground">
            {insight.title}
          </h3>
          <p className="mt-1 font-mono text-[11px] text-muted-foreground">
            {insight.model} · generated {formatDateTime(insight.generated_at)}
          </p>
        </div>
        <Badge
          variant="outline"
          className={cn("h-5 shrink-0 rounded-full px-2 text-[10px] font-medium", severity.className)}
          title="How much the observed visual change may warrant teacher review. Not a judgment about students."
        >
          {severity.label}
        </Badge>
      </div>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        {blocks.map(({ label, icon: Icon, text }) => (
          <div key={label} className="rounded-lg border border-border bg-background/30 p-3">
            <p className="flex items-center gap-1.5 text-[10px] font-medium tracking-wide text-muted-foreground uppercase">
              <Icon className="size-3.5" aria-hidden="true" />
              {label}
            </p>
            <p className="mt-2 text-xs leading-relaxed text-foreground/90">{text}</p>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-border bg-background/30 p-3">
        <p className="flex items-center gap-1.5 text-[10px] font-medium tracking-wide text-muted-foreground uppercase">
          <ShieldAlert className="size-3.5" aria-hidden="true" />
          Evidence from stored metrics
        </p>
        <ul className="mt-2 space-y-1.5">
          {insight.evidence.map((item, index) => (
            <li
              key={`${index}-${item}`}
              className="flex items-start gap-2 text-xs leading-relaxed text-foreground/90"
            >
              <span
                className="mt-1.5 size-1.5 shrink-0 rounded-full bg-sky-400"
                aria-hidden="true"
              />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export function InsightsPanel({
  selectedSessionId,
  activeSessionId,
  detailRefreshKey,
}) {
  const [retryTick, setRetryTick] = useState(0);
  const poll = Boolean(selectedSessionId && selectedSessionId === activeSessionId);
  const state = useSessionInsight(selectedSessionId, {
    poll,
    refreshKey: `${detailRefreshKey}:${retryTick}`,
  });
  const data = state.data;
  const quality = data?.data_quality;
  const insight = data?.insight;
  const canGenerate = Boolean(data?.can_generate);
  const isSelectedLive = Boolean(selectedSessionId && selectedSessionId === activeSessionId);
  const qualityMeta = quality ? QUALITY_META[quality.level] || QUALITY_META.low : null;

  return (
    <section
      id="ai-insights"
      aria-labelledby="ai-insights-heading"
      className="rounded-xl border border-border bg-card"
    >
      <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-4 sm:px-5">
        <div>
          <h2
            id="ai-insights-heading"
            className="text-base font-semibold tracking-tight text-foreground"
          >
            AI classroom insights
          </h2>
          <p className="mt-1 max-w-[76ch] text-xs leading-relaxed text-muted-foreground">
            Gemini summarizes stored aggregate metrics on request. Only counts, percentages, and
            trends are sent to the provider — never camera frames or individual identities.
          </p>
        </div>
        <div className="flex size-8 shrink-0 items-center justify-center rounded-lg border border-border bg-background/40 text-sky-300">
          <Sparkles className="size-4" aria-hidden="true" />
        </div>
      </div>

      <div className="px-4 py-4 sm:px-5">
        {!selectedSessionId ? (
          <div className="flex flex-col items-center justify-center py-10 text-center">
            <div className="mb-3 flex size-11 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
              <Lightbulb className="size-5" aria-hidden="true" />
            </div>
            <p className="text-sm font-medium text-foreground">No session selected</p>
            <p className="mt-1 max-w-[46ch] text-xs leading-relaxed text-muted-foreground">
              Start monitoring or pick a session from history or the analytics filter to review
              data quality and generate a grounded insight.
            </p>
          </div>
        ) : state.status === "loading" ? (
          <InsightSkeleton />
        ) : state.status === "error" ? (
          <Alert
            variant="destructive"
            className="border border-red-500/25 bg-red-500/[0.06] px-3 py-3"
          >
            <AlertTriangle className="size-4" aria-hidden="true" />
            <AlertTitle>Insight status could not be loaded</AlertTitle>
            <AlertDescription className="text-red-200/80">
              {state.error?.message || "The insight request failed."}
            </AlertDescription>
            <div className="col-start-2 mt-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setRetryTick((value) => value + 1)}
                className="h-7 border-red-400/30 bg-transparent text-xs text-red-100 hover:bg-red-500/10 hover:text-red-50"
              >
                <RefreshCw className="size-3" aria-hidden="true" />
                Retry
              </Button>
            </div>
          </Alert>
        ) : data ? (
          <div className="space-y-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
              <div className="min-w-0 space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-medium text-foreground">
                    Session <span className="font-mono">{shortSessionId(data.session_id)}</span>
                    {isSelectedLive ? (
                      <span className="ml-2 text-xs font-normal text-emerald-300">Live</span>
                    ) : null}
                  </p>
                  {qualityMeta ? (
                    <Badge
                      variant="outline"
                      className={cn(
                        "h-5 shrink-0 rounded-full px-2 text-[10px] font-medium",
                        qualityMeta.className,
                      )}
                      title="Quality of the stored aggregate data available for an insight."
                    >
                      {qualityMeta.label}
                    </Badge>
                  ) : null}
                </div>
                {quality ? (
                  <>
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted-foreground">
                      <span className="inline-flex items-center gap-1.5">
                        <Database className="size-3" aria-hidden="true" />
                        {formatNumber(quality.snapshot_count)}{" "}
                        {quality.snapshot_count === 1 ? "snapshot" : "snapshots"}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>
                        {formatNumber(quality.total_person_observations)} person observations
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>{formatDuration(quality.duration_seconds)}</span>
                    </p>
                    {!quality.sufficient ? (
                      <ul className="space-y-1">
                        {quality.reasons.map((reason) => (
                          <li
                            key={reason}
                            className="text-[11px] leading-relaxed text-amber-100/85"
                          >
                            {reason}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </>
                ) : null}
                {state.refreshing ? (
                  <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <LoaderCircle className="size-3 animate-spin" aria-hidden="true" />
                    Refreshing data quality…
                  </span>
                ) : null}
              </div>

              <div className="flex shrink-0 flex-col items-start gap-1.5 lg:items-end">
                <Button
                  type="button"
                  size="sm"
                  onClick={state.generate}
                  disabled={!canGenerate || state.generating}
                  aria-busy={state.generating}
                  title={
                    canGenerate
                      ? "Ask Gemini to summarize the stored aggregate metrics for this session"
                      : "More monitoring data is required before an insight can be generated"
                  }
                  className="h-8 bg-primary text-xs text-primary-foreground hover:bg-primary/80 disabled:opacity-50"
                >
                  {state.generating ? (
                    <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Sparkles className="size-3.5" aria-hidden="true" />
                  )}
                  {state.generating
                    ? "Generating…"
                    : insight
                      ? "Regenerate insight"
                      : "Generate insight"}
                </Button>
                {!canGenerate ? (
                  <span className="text-[11px] text-muted-foreground">
                    {isSelectedLive
                      ? "Available after a few seconds of stored activity."
                      : "This session does not have enough stored activity."}
                  </span>
                ) : null}
              </div>
            </div>

            {state.error ? (
              <div className="flex items-start gap-2 rounded-lg border border-amber-400/25 bg-amber-400/[0.06] px-3 py-2 text-[11px] leading-relaxed text-amber-100/90">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-300" aria-hidden="true" />
                Latest refresh failed: {state.error.message} Showing the last loaded insight state.
              </div>
            ) : null}

            {state.generateError ? (
              <Alert
                variant="destructive"
                className="border border-red-500/25 bg-red-500/[0.06] px-3 py-3"
              >
                <AlertTriangle className="size-4" aria-hidden="true" />
                <AlertTitle>Insight could not be generated</AlertTitle>
                <AlertDescription className="text-red-200/80">
                  {state.generateError.message || "The insight request failed."}
                </AlertDescription>
              </Alert>
            ) : null}

            {insight ? (
              <InsightBody insight={insight} />
            ) : canGenerate ? (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-background/20 px-4 py-8 text-center">
                <div className="mb-3 flex size-10 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
                  {state.generating ? (
                    <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Sparkles className="size-4" aria-hidden="true" />
                  )}
                </div>
                <p className="text-sm font-medium text-foreground">
                  {state.generating ? "Generating insight from stored metrics" : "No insight generated yet"}
                </p>
                <p className="mt-1 max-w-[58ch] text-xs leading-relaxed text-muted-foreground">
                  {state.generating
                    ? "Gemini is summarizing the session's activity distribution and trend. This can take a few seconds."
                    : "Select Generate insight to ask Gemini for a summary, observed pattern, recommendation, and evidence grounded in the stored metrics."}
                </p>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-background/20 px-4 py-8 text-center">
                <div className="mb-3 flex size-10 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
                  <Database className="size-4" aria-hidden="true" />
                </div>
                <p className="text-sm font-medium text-foreground">Not enough data yet</p>
                <p className="mt-1 max-w-[58ch] text-xs leading-relaxed text-muted-foreground">
                  AI insights are only generated after the backend stores enough aggregate
                  observations. Keep monitoring, or choose a longer session.
                </p>
              </div>
            )}

            <p className="text-[11px] leading-relaxed text-muted-foreground">
              AI output is derived only from stored posture and movement counts. It cannot detect
              attention, emotion, or learning quality and is a decision-support note for teacher
              review, not an automated judgment.
            </p>
          </div>
        ) : null}
      </div>
    </section>
  );
}
