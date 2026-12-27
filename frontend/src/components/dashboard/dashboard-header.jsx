import {
  LoaderCircle,
  ScanFace,
  Wifi,
  WifiOff,
} from "lucide-react";
import { API_BASE_URL } from "@/lib/api";
import { StatusPill } from "./status-pill";

function backendPill(health) {
  if (health.status === "ok") {
    return (
      <StatusPill
        tone="ok"
        icon={Wifi}
        title={`Backend connected at ${API_BASE_URL}`}
      >
        Backend online
      </StatusPill>
    );
  }
  if (health.status === "offline") {
    return (
      <StatusPill
        tone="danger"
        icon={WifiOff}
        title={health.error?.message || `Cannot reach ${API_BASE_URL}`}
      >
        Backend offline
      </StatusPill>
    );
  }
  return (
    <StatusPill tone="info" icon={LoaderCircle} spin title="Checking backend health">
      Checking backend
    </StatusPill>
  );
}

export function DashboardHeader({ health }) {
  return (
    <header className="border-b border-border/80 bg-[#0b1119]">
      <div className="mx-auto flex h-16 w-full max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-sky-400/25 bg-sky-400/10 text-sky-300">
            <ScanFace className="size-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold tracking-tight text-foreground sm:text-base">
              Smart Attend
            </p>
            <p className="text-[10px] font-medium tracking-[0.2em] text-muted-foreground uppercase">
              Monitoring console
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="hidden text-right md:block">
            <p className="text-xs font-medium text-foreground/90">Local CV pipeline</p>
            <p className="font-mono text-[11px] text-muted-foreground">
              {API_BASE_URL.replace(/^https?:\/\//, "")}
            </p>
          </div>
          {backendPill(health)}
        </div>
      </div>
    </header>
  );
}
