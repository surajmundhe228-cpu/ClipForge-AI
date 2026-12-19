"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, History, RefreshCw, Search, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { ApiError, api } from "@/lib/api";
import type { Job } from "@/lib/types";
import { JobCard } from "@/components/job-card";
import { StatusBadge } from "@/components/status-badge";
import { formatDuration } from "@/lib/format";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "completed", label: "Ready" },
  { id: "processing", label: "Processing" },
  { id: "queued", label: "Queued" },
  { id: "failed", label: "Failed" },
];

export default function HistoryPage() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [refreshing, setRefreshing] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);

  const load = async (silent = false) => {
    if (!silent) setRefreshing(true);
    try {
      const data = await api.listJobs(300);
      setJobs(data.jobs);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not load history."));
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const filtered = useMemo(() => {
    const list = jobs || [];
    const q = query.trim().toLowerCase();
    return list.filter((job) => {
      if (filter !== "all" && job.status !== filter) return false;
      if (!q) return true;
      const title = (job.source_title || job.original_filename || job.source_value || "").toLowerCase();
      return title.includes(q) || job.id.toLowerCase().includes(q);
    });
  }, [jobs, query, filter]);

  const stats = useMemo(() => {
    const list = jobs || [];
    const completed = list.filter((j) => j.status === "completed");
    const clips = completed.reduce((sum, j) => sum + (j.clips?.length || 0), 0);
    const seconds = completed.reduce((sum, j) => sum + (j.summary?.total_seconds || 0), 0);
    return { total: list.length, completed: completed.length, clips, seconds };
  }, [jobs]);

  const remove = async (id: string) => {
    if (!window.confirm("Delete this job and its clips? This cannot be undone.")) return;
    setDeleting(id);
    try {
      await api.deleteJob(id);
      setJobs((prev) => (prev ? prev.filter((j) => j.id !== id) : prev));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not delete this job."));
    } finally {
      setDeleting(null);
    }
  };

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Workspace</p>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">Processing history</h1>
          <p className="mt-1.5 text-sm text-zinc-400">
            Every video you have analyzed, with its clips and results.
          </p>
        </div>
        <button type="button" onClick={() => load()} className="btn btn-secondary !py-2 !text-xs" disabled={refreshing}>
          <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Total jobs", value: stats.total },
          { label: "Completed", value: stats.completed },
          { label: "Clips created", value: stats.clips },
          { label: "Processing time", value: formatDuration(stats.seconds) },
        ].map((item) => (
          <div key={item.label} className="panel p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">{item.label}</p>
            <p className="mt-1.5 text-2xl font-semibold tabular-nums text-white">{item.value}</p>
          </div>
        ))}
      </div>

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by title or job id"
            className="input pl-9"
          />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`rounded-xl border px-3 py-2 text-xs font-medium transition-colors ${
                filter === f.id
                  ? "border-violet-400/40 bg-violet-500/15 text-violet-100"
                  : "border-white/[0.08] bg-white/[0.03] text-zinc-400 hover:text-zinc-100"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <div className="panel mb-5 p-5 text-sm text-rose-200">
          <p className="font-semibold">{error.title}</p>
          <p className="mt-1 text-rose-200/75">{error.message}</p>
          <button type="button" onClick={() => load()} className="btn btn-secondary mt-3 !py-2 !text-xs">
            Try again
          </button>
        </div>
      ) : null}

      {jobs === null ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="panel h-[176px] animate-pulse p-5" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="panel flex flex-col items-center justify-center px-6 py-16 text-center">
          <span className="grid h-12 w-12 place-items-center rounded-2xl border border-white/[0.08] bg-white/[0.03] text-violet-300">
            <History className="h-5 w-5" />
          </span>
          <h3 className="mt-4 text-base font-semibold text-white">
            {jobs.length === 0 ? "No jobs yet" : "No matching jobs"}
          </h3>
          <p className="mt-1 max-w-md text-sm leading-relaxed text-zinc-400">
            {jobs.length === 0
              ? "Analyze your first video from the dashboard to see it here."
              : "Try a different search term or filter."}
          </p>
          {jobs.length === 0 ? (
            <Link href="/" className="btn btn-primary mt-5 !py-2 !text-xs">
              Go to dashboard <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          ) : null}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          <AnimatePresence>
            {filtered.map((job) => (
              <motion.div
                key={job.id}
                layout
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.96 }}
                className="relative"
              >
                <JobCard job={job} />
                <button
                  type="button"
                  onClick={() => remove(job.id)}
                  disabled={deleting === job.id}
                  className="absolute right-3 top-3 rounded-lg border border-white/[0.08] bg-black/40 p-1.5 text-zinc-400 backdrop-blur transition-colors hover:border-rose-400/30 hover:text-rose-300"
                  title="Delete job"
                  aria-label="Delete job"
                >
                  <Trash2 className={`h-3.5 w-3.5 ${deleting === job.id ? "animate-pulse" : ""}`} />
                </button>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}