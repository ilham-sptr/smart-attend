import {
  Activity,
  Armchair,
  CircleHelp,
  Footprints,
  LoaderCircle,
  PersonStanding,
  Users,
  WifiOff,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { ACTIVITIES } from "@/lib/constants";
import { formatNumber, formatPercentage, formatTime } from "@/lib/format";
import { cn } from "@/lib/utils";

const ACTIVITY_ICONS = {
  sitting: Armchair,
  standing: PersonStanding,
  moving: Footprints,
  unknown: CircleHelp,
};

export function ActivityOverview({ activeSession, livePayload, connection }) {
  const active = Boolean(activeSession);
  const payloadMatches = Boolean(
    activeSession && livePayload && livePayload.session_id === activeSession.id,
  );
  const connected = connection.status === "connected";

  let counts = { sitting: 0, standing: 0, moving: 0, unknown: 0 };
  if (payloadMatches) {
    for (const detection of livePayload.detections) {
      const key = Object.hasOwn(counts, detection.activity) ? detection.activity : "unknown";
      counts[key] += 1;
    }
  }
  const people = payloadMatches ? Number(livePayload.people_count) || 0 : 0;

  return (
    <section
      aria-labelledby="activity-overview-heading"
      className="flex h-full flex-col rounded-xl border border-border bg-card"
    >
      <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-4 sm:px-5">
        <div>
          <h2
            id="activity-overview-heading"
            className="text-base font-semibold tracking-tight text-foreground"
          >
            Activity overview
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
            Latest frame-level sample received from the CV pipeline.
          </p>
        </div>
        <div className="flex size-8 shrink-0 items-center justify-center rounded-lg border border-border bg-background/40 text-sky-300">
          <Activity className="size-4" aria-hidden="true" />
        </div>
      </div>

      <div className="flex flex-1 flex-col px-4 py-4 sm:px-5">
        {!active ? (
          <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
            <div className="mb-3 flex size-11 items-center justify-center rounded-xl border border-border bg-background/40 text-muted-foreground">
              <Users className="size-5" aria-hidden="true" />
            </div>
            <p className="text-sm font-medium text-foreground">No live session</p>
            <p className="mt-1 max-w-[28ch] text-xs leading-relaxed text-muted-foreground">
              Start monitoring to see people and posture counts derived from actual backend
              detections.
            </p>
          </div>
        ) : !payloadMatches ? (
          <div className="space-y-4" aria-live="polite">
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
              Waiting for the first detection update
              {!connected ? " (WebSocket reconnecting)" : ""}
            </div>
            <div className="space-y-2">
              <Skeleton className="h-3 w-28 bg-muted" />
              <Skeleton className="h-14 w-32 bg-muted" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              {ACTIVITIES.map((activity) => (
                <div
                  key={activity.key}
                  className="rounded-lg border border-border bg-background/30 p-3"
                >
                  <Skeleton className="mb-3 h-3 w-16 bg-muted" />
                  <Skeleton className="h-6 w-10 bg-muted" />
                  <Skeleton className="mt-3 h-1 w-full bg-muted" />
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="flex flex-1 flex-col gap-4">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                  <Users className="size-3.5" aria-hidden="true" />
                  People detected
                </div>
                <span
                  className="font-mono text-[11px] text-muted-foreground"
                  title={`Detection payload timestamp: ${livePayload.timestamp}`}
                >
                  {formatTime(livePayload.timestamp)}
                </span>
              </div>
              <div className="mt-1.5 flex items-end justify-between gap-3">
                <span className="font-mono text-5xl leading-none font-semibold tracking-tight text-foreground tabular-nums">
                  {formatNumber(people)}
                </span>
                <span className="pb-1 text-[11px] leading-snug text-muted-foreground">
                  temporary tracks
                  <br />
                  in this sample
                </span>
              </div>
            </div>

            {!connected ? (
              <div className="flex items-start gap-2 rounded-lg border border-amber-400/25 bg-amber-400/[0.06] px-3 py-2 text-[11px] leading-relaxed text-amber-100/90">
                <WifiOff className="mt-0.5 size-3.5 shrink-0 text-amber-300" aria-hidden="true" />
                Showing the last received sample from {formatTime(livePayload.timestamp)}. Live
                counts pause while the WebSocket reconnects.
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-2">
              {ACTIVITIES.map((activity) => {
                const Icon = ACTIVITY_ICONS[activity.key] || CircleHelp;
                const count = counts[activity.key] || 0;
                const share = people > 0 ? (count / people) * 100 : 0;
                return (
                  <div
                    key={activity.key}
                    className="rounded-lg border border-border bg-background/30 p-3"
                    title={`${activity.label}: ${activity.description}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        <Icon
                          className="size-3.5 shrink-0"
                          style={{ color: activity.color }}
                          aria-hidden="true"
                        />
                        {activity.label}
                      </span>
                      <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                        {formatPercentage(share)}
                      </span>
                    </div>
                    <p className="mt-1.5 font-mono text-2xl leading-none font-semibold text-foreground tabular-nums">
                      {formatNumber(count)}
                    </p>
                    <div
                      className="mt-3 h-1 w-full overflow-hidden rounded-full bg-muted"
                      role="presentation"
                    >
                      <div
                        className={cn("h-full rounded-full")}
                        style={{
                          width: `${Math.min(Math.max(share, 0), 100)}%`,
                          backgroundColor: activity.color,
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            <p className="mt-auto pt-1 text-[11px] leading-relaxed text-muted-foreground">
              Unknown is a valid category when posture or movement cannot be classified
              confidently. Labels describe posture and movement, not attention.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
