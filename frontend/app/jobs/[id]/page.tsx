"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw, RotateCcw } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { ApiError, api } from "@/lib/api";
import type { Job } from "@/lib/types";
import { formatBytes, formatDuration } from "@/lib/format";
import { StatusBadge } from "@/components/status-badge";
import { StageTimeline } from "@/components/stage-timeline";

export default function JobProcessingPage() {
  const params = useParams<{ id: string }>();
  const jobId = params?.id || "";
  const router = useRouter();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const redirected = useRef(false);

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    let timer: number | undefined;

    const load = async () => {
      try {
        const data = await api.getJob(jobId);
        if (cancelled) return;
        setJob(data.job);
        setError(null);
        if (data.job.status === "completed" && !redirected.current) {
          redirected.current = true;
          window.setTimeout(() => router.push(`/results/${jobId}`), 600);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof ApiError ? err : new ApiError("Could not load this job."));
      }
    };

    load();
    timer = window.setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, 1300);

    return () => {
      cancelled = true;
      if (timer) window.clearInterval(timer);
    };
  }, [jobId, router]);

  const retry = async () => {
    if (!job) return;
    setRegenerating(true);
    try {
      const data = await api.regenerateJob(job.id, job.options || {}, false);
      setJob(data.job);
      setError(null);
      redirected.current = false;
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not restart this job."));
    } finally {
      setRegenerating(false);
    }
  };

  if (!job && !error) {
    return (
      <div className="mx-auto max-w-3xl">
        <div className="panel animate-pulse p-8">
          <div className="h-6 w-48 rounded bg-white/[0.07]" />
          <div className="mt-6 space-y-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-12 rounded-xl bg-white/[0.05]" />
            ))}
          </div>
        </div>
      </div>
    );
  }

  if (error && !job) {
    return (
      <div className="mx-auto max-w-3xl">
        <div className="panel p-8 text-center">
          <p className="text-base font-semibold text-white">{error.title}</p>
          <p className="mt-2 text-sm text-zinc-400">{error.message}</p>
          <Link href="/" className="btn btn-secondary mt-6">
            <ArrowLeft className="h-4 w-4" /> Back to dashboard
          </Link>
        </div>
      </div>
    );
  }

  const j = job!;
  const media = j.metadata?.media || j.summary?.media || {};
  const title = j.source_title || (j.source_type === "upload" ? j.original_filename : j.source_value) || "Untitled video";

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-6 flex items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-zinc-400 transition-colors hover:text-zinc-100">
          <ArrowLeft className="h-4 w-4" /> Dashboard
        </Link>
        <StatusBadge status={j.status} />
      </div>

      <div className="panel p-6 sm:p-8">
        <p className="eyebrow">{j.source_type === "upload" ? "Uploaded file" : j.metadata?.platform || "Video link"}</p>
        <h1 className="mt-1.5 text-balance text-2xl font-semibold tracking-tight text-white sm:text-3xl">{title}</h1>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-500">
          {media.duration ? <span>{formatDuration(media.duration)}</span> : null}
          {media.width && media.height ? <span>{media.width}×{media.height}</span> : null}
          {media.fps ? <span>{Math.round(media.fps)} fps</span> : null}
          {media.size_bytes ? <span>{formatBytes(media.size_bytes)}</span> : null}
          {media.has_audio === false ? <span className="text-amber-300">No audio track</span> : null}
        </div>

        <div className="mt-6">
          <div className="mb-2 flex items-center justify-between text-sm">
            <span className="font-medium text-zinc-200">{j.current_stage_label || "Preparing"}</span>
            <span className="font-semibold tabular-nums text-violet-200">{Math.round(j.progress || 0)}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-white/[0.07]">
            <motion.div
              className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400"
              initial={{ width: 0 }}
              animate={{ width: `${Math.max(2, j.progress || 0)}%` }}
              transition={{ duration: 0.6, ease: "easeOut" }}
            />
          </div>
          {j.message ? <p className="mt-2 text-[13px] leading-relaxed text-zinc-400">{j.message}</p> : null}
        </div>

        {j.stages && j.stages.length > 0 ? (
          <div className="mt-7 border-t border-white/[0.06] pt-6">
            <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">Processing steps</p>
            <StageTimeline stages={j.stages} />
          </div>
        ) : null}

        {j.status === "failed" ? (
          <AnimatePresence>
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              className="mt-6 rounded-2xl border border-rose-400/25 bg-rose-500/[0.08] p-5"
            >
              <p className="text-base font-semibold text-rose-100">{j.error?.title || "Processing failed"}</p>
              <p className="mt-1.5 text-sm leading-relaxed text-rose-100/80">{j.error?.message || j.message}</p>
              {j.error?.hint ? <p className="mt-2 text-xs leading-relaxed text-rose-200/70">{j.error.hint}</p> : null}
              {j.error?.details ? (
                <details className="mt-2 text-xs text-rose-200/55">
                  <summary className="cursor-pointer select-none">Technical details</summary>
                  <pre className="mt-1 max-h-36 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px]">{j.error.details}</pre>
                </details>
              ) : null}
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={retry} disabled={regenerating} className="btn btn-primary !py-2 !text-xs">
                  {regenerating ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />}
                  Try again
                </button>
                <Link href="/" className="btn btn-secondary !py-2 !text-xs">
                  Back to dashboard
                </Link>
              </div>
            </motion.div>
          </AnimatePresence>
        ) : null}

        {j.status === "completed" ? (
          <div className="mt-6 flex items-center gap-2 text-sm text-emerald-300">
            <RefreshCw className="h-4 w-4 animate-spin" />
            Opening results…
          </div>
        ) : null}
      </div>

      {j.summary?.warnings && j.summary.warnings.length > 0 ? (
        <div className="mt-4 panel p-5">
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-300/80">Notes</p>
          <ul className="mt-2 space-y-1.5">
            {j.summary.warnings.map((w, i) => (
              <li key={i} className="text-[12px] leading-relaxed text-zinc-400">• {w}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}