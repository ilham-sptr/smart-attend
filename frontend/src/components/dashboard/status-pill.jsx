import { cn } from "@/lib/utils";

const TONES = {
  ok: "border-emerald-400/25 bg-emerald-400/10 text-emerald-200",
  warn: "border-amber-400/25 bg-amber-400/10 text-amber-200",
  danger: "border-red-400/25 bg-red-400/10 text-red-200",
  info: "border-sky-400/25 bg-sky-400/10 text-sky-200",
  neutral: "border-border bg-background/40 text-muted-foreground",
};

export function StatusPill({
  tone = "neutral",
  icon: Icon,
  spin = false,
  dot = false,
  children,
  title,
  className,
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium whitespace-nowrap",
        TONES[tone] || TONES.neutral,
        className,
      )}
    >
      {Icon ? (
        <Icon className={cn("size-3.5 shrink-0", spin && "animate-spin")} />
      ) : dot ? (
        <span className="size-1.5 shrink-0 rounded-full bg-current" aria-hidden="true" />
      ) : null}
      {children}
    </span>
  );
}
