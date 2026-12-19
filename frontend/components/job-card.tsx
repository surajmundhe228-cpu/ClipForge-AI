"use client";

import Link from "next/link";
import { ArrowUpRight, Clock3, Film, Link2, Upload, Volume2, VolumeX } from "lucide-react";
import type { Job } from "@/lib/types";
import { formatDate, formatDuration, relativeTime } from "@/lib/format";
import { StatusBadge } from "./status-badge";

export function jobHref(job: Job): string {
  if (job.status === "completed") return `/results/${job.id}`;
  return `/jobs/${job.id}`;
}

export function JobCard({ job, actions }: { job: Job; actions?: React.ReactNode }) {
  const media = job.metadata?.media || job.summary?.media || {};
  const title = job.source_title || (job.source_type === "upload" ? job.original_filename : job.source_value) || "Untitled video";
  const clipCount = job.clips?.length || 0;

  return (
    <div className="panel group relative flex flex-col gap-4 p-5 transition-colors hover:border-white/[0.16]">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-white/[0.08] bg-white/[0.04] text-violet-300">
            {job.source_type === "upload" ? <Upload className="h-[18px] w-[18px]" /> : <Link2 className="h-[18px] w-[18px]" />}
          </span>
          <div className="min-w-0">
            <Link href={jobHref(job)} className="block truncate text-[15px] font-semibold text-white transition-colors hover:text-violet-200" title={title}>
              {title}
            </Link>
            <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-zinc-500">
              <span className="uppercase tracking-wide">{job.source_type === "upload" ? "Uploaded file" : job.metadata?.platform || "Video link"}</span>
              {media.duration ? (
                <span className="inline-flex items-center gap-1">
                  <Clock3 className="h-3 w-3" /> {formatDuration(media.duration)}
                </span>
              ) : null}
              {media.has_audio === false ? (
                <span className="inline-flex items-center gap-1 text-amber-300/80">
                  <VolumeX className="h-3 w-3" /> No audio
                </span>
              ) : null}
              <span title={formatDate(job.created_at)}>{relativeTime(job.created_at)}</span>
            </div>
          </div>
        </div>
        <StatusBadge status={job.status} />
      </div>

      {job.status === "processing" || job.status === "queued" ? (
        <div>
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="truncate pr-2 text-zinc-300">{job.message || "Waiting in queue"}</span>
            <span className="font-semibold text-violet-200">{Math.round(job.progress || 0)}%</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.07]">
            <div
              className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400 transition-[width] duration-700"
              style={{ width: `${Math.max(2, job.progress || 0)}%` }}
            />
          </div>
        </div>
      ) : null}

      {job.status === "failed" ? (
        <p className="rounded-xl border border-rose-400/15 bg-rose-400/[0.06] px-3 py-2 text-xs leading-relaxed text-rose-200/90">
          {job.error?.message || job.message || "Processing failed."}
        </p>
      ) : null}

      {job.status === "completed" ? (
        <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-300">
          <span className="chip">
            <Film className="h-3.5 w-3.5 text-violet-300" /> {clipCount} {clipCount === 1 ? "clip" : "clips"}
          </span>
          {job.content_type_label ? <span className="chip">{job.content_type_label}</span> : null}
          {job.clips?.[0] ? (
            <span className="chip">
              {job.clips[0].width}×{job.clips[0].height}
            </span>
          ) : null}
          {typeof job.summary?.total_seconds === "number" ? <span className="chip">{formatDuration(job.summary.total_seconds)} work</span> : null}
        </div>
      ) : null}

      <div className="mt-auto flex items-center justify-between gap-2 pt-1">
        <Link href={jobHref(job)} className="inline-flex items-center gap-1 text-sm font-semibold text-violet-300 transition-colors hover:text-violet-100">
          {job.status === "completed" ? "Open clips" : job.status === "failed" ? "View details" : "View progress"}
          <ArrowUpRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
        </Link>
        {actions}
      </div>
    </div>
  );
}
