import { Skeleton } from "@/components/ui/skeleton";

export function ActivityDistributionSkeleton() {
  return (
    <div className="mt-3 space-y-2">
      {Array.from({ length: 4 }).map((_, index) => (
        <div key={index} className="flex items-center justify-between gap-3">
          <Skeleton className="h-3 w-24 bg-muted" />
          <Skeleton className="h-3 w-20 bg-muted" />
        </div>
      ))}
    </div>
  );
}

export function AnalyticsChartsSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-5 border-t border-border pt-4 lg:grid-cols-[minmax(250px,0.85fr)_minmax(0,1.7fr)]">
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
  );
}
