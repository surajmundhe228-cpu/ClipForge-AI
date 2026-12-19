"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, History, RefreshCw } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import type { Job } from "@/lib/types";
import { JobCard } from "./job-card";

export function RecentJobs({ limit = 3 }: { limit?: number }) {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (silent = false) => {
    if (!silent) setRefreshing(true);
    try {
      const data = await api.listJobs(Math.max(limit, 12));
      setJobs(data.jobs);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not load recent jobs."));
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") load(true);
    }, 6000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const visible = (jobs || []).slice(0, limit);

  return (
    <section className="mt-12">
      <div className="mb-4 flex items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Your workspace</p>
          <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-white sm:text-2xl">Recent jobs</h2>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => load()} className="btn btn-ghost !px-2.5 !py-2" aria-label="Refresh recent jobs" title="Refresh">
            <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
          </button>
          <Link href="/history" className="btn btn-secondary !py-2 !text-xs">
            View all <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {error && !jobs ? (
        <div className="panel p-6 text-sm text-rose-200">
          <p className="font-semibold">{error.title}</p>
          <p className="mt-1 text-rose-200/75">{error.message}</p>
          <button type="button" onClick={() => load()} className="btn btn-secondary mt-4 !py-2 !text-xs">
            Try again
          </button>
        </div>
      ) : jobs === null ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((index) => (
            <div key={index} className="panel h-[176px] animate-pulse p-5">
              <div className="flex gap-3">
                <div className="h-10 w-10 rounded-xl bg-white/[0.06]" />
                <div className="flex-1 space-y-2">
                  <div className="h-4 w-2/3 rounded bg-white/[0.07]" />
                  <div className="h-3 w-1/2 rounded bg-white/[0.05]" />
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : visible.length === 0 ? (
        <div className="panel flex flex-col items-center justify-center px-6 py-12 text-center">
          <span className="grid h-12 w-12 place-items-center rounded-2xl border border-white/[0.08] bg-white/[0.03] text-violet-300">
            <History className="h-5 w-5" />
          </span>
          <h3 className="mt-4 text-base font-semibold text-white">No jobs yet</h3>
          <p className="mt-1 max-w-md text-sm leading-relaxed text-zinc-400">
            Add a public video link or upload a file above. Your finished clips and their details will show up here.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {visible.map((job) => (
            <JobCard key={job.id} job={job} />
          ))}
        </div>
      )}
    </section>
  );
}
