import { AlertTriangle, CheckCircle2, Clock3, Loader2, XCircle } from "lucide-react";
import type { JobStatus } from "@/lib/types";

export function StatusBadge({ status, compact = false }: { status: JobStatus | string; compact?: boolean }) {
  const map: Record<string, { label: string; className: string; icon: React.ReactNode }> = {
    completed: {
      label: "Ready",
      className: "border-emerald-400/25 bg-emerald-400/10 text-emerald-300",
      icon: <CheckCircle2 className="h-3.5 w-3.5" />,
    },
    processing: {
      label: "Processing",
      className: "border-violet-400/25 bg-violet-400/10 text-violet-200",
      icon: <Loader2 className="h-3.5 w-3.5 animate-spin" />,
    },
    queued: {
      label: "Queued",
      className: "border-amber-400/25 bg-amber-400/10 text-amber-200",
      icon: <Clock3 className="h-3.5 w-3.5" />,
    },
    failed: {
      label: "Failed",
      className: "border-rose-400/25 bg-rose-400/10 text-rose-300",
      icon: <XCircle className="h-3.5 w-3.5" />,
    },
  };
  const item = map[status] || {
    label: status || "Unknown",
    className: "border-white/10 bg-white/5 text-zinc-300",
    icon: <AlertTriangle className="h-3.5 w-3.5" />,
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold ${item.className}`}
    >
      {item.icon}
      {!compact && item.label}
    </span>
  );
}
