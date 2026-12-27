"use client";

import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ACTIVITIES } from "@/lib/constants";
import {
  formatDateTimeLong,
  formatNumber,
  formatTime,
} from "@/lib/format";

function DistributionTooltip({ active, payload, total }) {
  if (!active || !payload?.length) return null;
  const item = payload[0].payload;
  const share = total > 0 ? (item.value / total) * 100 : 0;
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs shadow-lg">
      <div className="flex items-center gap-2 font-medium text-foreground">
        <span
          className="size-2 rounded-full"
          style={{ backgroundColor: item.color }}
          aria-hidden="true"
        />
        {item.name}
      </div>
      <div className="mt-1 font-mono text-[11px] text-muted-foreground">
        {formatNumber(item.value)} observations · {share.toFixed(1)}%
      </div>
    </div>
  );
}

function TrendTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs shadow-lg">
      <p className="font-medium text-foreground">{formatDateTimeLong(point.timestamp)}</p>
      <div className="mt-1.5 space-y-1">
        {ACTIVITIES.map((activity) => (
          <div key={activity.key} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              <span
                className="size-1.5 rounded-full"
                style={{ backgroundColor: activity.color }}
                aria-hidden="true"
              />
              {activity.label}
            </span>
            <span className="font-mono text-foreground tabular-nums">
              {formatNumber(point[activity.key])}
            </span>
          </div>
        ))}
        <div className="mt-1 flex items-center justify-between gap-4 border-t border-border pt-1">
          <span className="text-muted-foreground">People detected</span>
          <span className="font-mono font-medium text-foreground tabular-nums">
            {formatNumber(point.people_count)}
          </span>
        </div>
      </div>
    </div>
  );
}

export function AnalyticsCharts({ data }) {
  const totals = data.summary.activity_totals;
  const distribution = ACTIVITIES.map((activity) => ({
    key: activity.key,
    name: activity.label,
    value: Number(totals[activity.key]) || 0,
    color: activity.color,
  }));
  const total = distribution.reduce((sum, item) => sum + item.value, 0);
  const nonZeroDistribution = distribution.filter((item) => item.value > 0);

  const trend = data.time_series.map((point) => ({
    ...point,
    label: formatTime(point.timestamp),
  }));
  const showDots = trend.length <= 12;

  return (
    <div className="grid grid-cols-1 divide-y divide-border border-t border-border lg:grid-cols-[minmax(250px,0.85fr)_minmax(0,1.7fr)] lg:divide-x lg:divide-y-0">
      <div className="p-4 sm:p-5">
        <div>
          <h3 className="text-sm font-medium text-foreground">Activity distribution</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Share of person observations across stored snapshots
          </p>
        </div>

        <div
          className="relative mx-auto mt-2 h-[210px] w-full max-w-[280px]"
          role="img"
          aria-label={`Activity distribution: ${distribution
            .map((item) => `${item.name} ${item.value}`)
            .join(", ")}`}
        >
          {total > 0 ? (
            <>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={nonZeroDistribution}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={62}
                    outerRadius={86}
                    paddingAngle={nonZeroDistribution.length > 1 ? 2 : 0}
                    startAngle={90}
                    endAngle={-270}
                    stroke="none"
                    isAnimationActive={false}
                  >
                    {nonZeroDistribution.map((item) => (
                      <Cell key={item.key} fill={item.color} />
                    ))}
                  </Pie>
                  <Tooltip content={<DistributionTooltip total={total} />} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                <span className="font-mono text-2xl leading-none font-semibold text-foreground tabular-nums">
                  {formatNumber(total)}
                </span>
                <span className="mt-1 text-[10px] tracking-wide text-muted-foreground uppercase">
                  observations
                </span>
              </div>
            </>
          ) : (
            <div className="flex h-full items-center justify-center rounded-full border border-dashed border-border text-center text-xs text-muted-foreground">
              No person observations
            </div>
          )}
        </div>

        <ul className="mt-3 space-y-2" aria-label="Activity distribution values">
          {distribution.map((item) => {
            const share = total > 0 ? (item.value / total) * 100 : 0;
            return (
              <li key={item.key} className="flex items-center justify-between gap-3 text-xs">
                <span className="flex items-center gap-2 text-foreground/90">
                  <span
                    className="size-2 rounded-full"
                    style={{ backgroundColor: item.color }}
                    aria-hidden="true"
                  />
                  {item.name}
                </span>
                <span className="flex items-center gap-2 font-mono tabular-nums">
                  <span className="text-foreground">{formatNumber(item.value)}</span>
                  <span className="w-11 text-right text-muted-foreground">
                    {share.toFixed(1)}%
                  </span>
                </span>
              </li>
            );
          })}
        </ul>
      </div>

      <div className="min-w-0 p-4 sm:p-5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h3 className="text-sm font-medium text-foreground">Activity trend</h3>
            <p className="mt-0.5 text-xs text-muted-foreground">
              People per activity category at each stored snapshot
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            {ACTIVITIES.map((activity) => (
              <span
                key={activity.key}
                className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground"
              >
                <span
                  className="h-0.5 w-3 rounded-full"
                  style={{ backgroundColor: activity.color }}
                  aria-hidden="true"
                />
                {activity.label}
              </span>
            ))}
          </div>
        </div>

        <div
          className="mt-3 h-[250px] w-full"
          role="img"
          aria-label={`Activity trend over ${trend.length} stored snapshots`}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={trend} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#1f2c3b" strokeDasharray="3 3" />
              <XAxis
                dataKey="label"
                tick={{ fill: "#8fa1b5", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "#263445" }}
                interval="preserveStartEnd"
                minTickGap={26}
              />
              <YAxis
                allowDecimals={false}
                tick={{ fill: "#8fa1b5", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={36}
                tickCount={4}
              />
              <Tooltip
                content={<TrendTooltip />}
                cursor={{ stroke: "#334155", strokeDasharray: "3 3" }}
              />
              {ACTIVITIES.map((activity) => (
                <Line
                  key={activity.key}
                  type="monotone"
                  dataKey={activity.key}
                  name={activity.label}
                  stroke={activity.color}
                  strokeWidth={2}
                  dot={
                    showDots
                      ? { r: 2.5, strokeWidth: 0, fill: activity.color }
                      : false
                  }
                  activeDot={{ r: 4, strokeWidth: 0, fill: activity.color }}
                  isAnimationActive={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>

        {trend.length === 1 ? (
          <p className="mt-2 text-[11px] text-muted-foreground">
            One snapshot stored so far. The trend builds as new 5-second snapshots are written.
          </p>
        ) : null}
      </div>
    </div>
  );
}
