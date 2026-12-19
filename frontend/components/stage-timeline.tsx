"use client";

import { CheckCircle2, Circle, Loader2, SkipForward, XCircle } from "lucide-react";
import type { Stage } from "@/lib/types";

const STATUS_ICON: Record<string, (props: { className?: string }) => React.ReactNode> = {
  done: ({ className }) => <CheckCircle2 className={className} />,
  active: ({ className }) => <Loader2 className={`${className} animate-spin`} />,
  skipped: ({ className }) => <SkipForward className={className} />,
  error: ({ className }) => <XCircle className={className} />,
  pending: ({ className }) => <Circle className={className} />,
};

const STATUS_COLOR: Record<string, string> = {
  done: "text-emerald-300 border-emerald-400/30 bg-emerald-400/10",
  active: "text-violet-200 border-violet-400/40 bg-violet-400/15",
  skipped: "text-zinc-400 border-white/10 bg-white/[0.04]",
  error: "text-rose-300 border-rose-400/30 bg-rose-400/10",
  pending: "text-zinc-500 border-white/[0.06] bg-white/[0.02]",
};

export function StageTimeline({ stages, compact = false }: { stages: Stage[]; compact?: boolean }) {
  return (
    <ol className="relative space-y-2">
      {stages.map((stage, index) => {
        const Icon = STATUS_ICON[stage.status] || STATUS_ICON.pending;
        const color = STATUS_COLOR[stage.status] || STATUS_COLOR.pending;
        const progress = Math.max(0, Math.min(100, stage.progress || 0));
        return (
          <li key={stage.key} className="flex items-start gap-3">
            <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-xl border ${color}`}>
              <Icon className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <p className={`text-[13px] font-semibold ${stage.status === "active" ? "text-white" : "text-zinc-200"}`}>
                  {stage.label}
                </p>
                <span className="text-[11px] tabular-nums text-zinc-500">
                  {stage.status === "done" ? "100%" : stage.status === "skipped" ? "—" : `${Math.round(progress)}%`}
                </span>
              </div>
              {stage.message ? (
                <p className="mt-0.5 text-[12px] leading-relaxed text-zinc-400">{stage.message}</p>
              ) : null}
              {(stage.status === "active" || stage.status === "done") && !compact ? (
                <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-white/[0.06]">
                  <div
                    className={`h-full rounded-full transition-[width] duration-500 ${
                      stage.status === "done" ? "bg-emerald-400/80" : "bg-gradient-to-r from-violet-500 to-sky-400"
                    }`}
                    style={{ width: `${stage.status === "done" ? 100 : Math.max(2, progress)}%` }}
                  />
                </div>
              ) : null}
              {index < stages.length - 1 ? (
                <div className="absolute left-4 mt-8 h-2 w-px bg-white/[0.06]" />
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}