"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ClipboardCopy,
  Download,
  FolderOpen,
  Hash,
  Heart,
  Play,
  RefreshCw,
  RotateCcw,
  Share2,
  ThumbsDown,
  ThumbsUp,
  X,
  Zap,
} from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { ApiError, api, clipDownloadUrl, clipStreamUrl, zipDownloadUrl } from "@/lib/api";
import type { Clip, Job } from "@/lib/types";
import {
  classNames,
  copyText,
  formatBytes,
  formatClipLength,
  formatDuration,
  scoreTone,
} from "@/lib/format";
import { StatusBadge } from "@/components/status-badge";

function ScoreRing({ score }: { score: number }) {
  const tone = scoreTone(score);
  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const dash = (Math.max(0, Math.min(100, score)) / 100) * circumference;
  return (
    <div className="relative grid h-[68px] w-[68px] place-items-center">
      <svg viewBox="0 0 64 64" className="h-full w-full -rotate-90">
        <circle cx="32" cy="32" r={radius} fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="5" />
        <circle
          cx="32"
          cy="32"
          r={radius}
          fill="none"
          stroke={tone.ring}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={`${dash} ${circumference - dash}`}
          style={{ transition: "stroke-dasharray 0.6s ease" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <span className={`text-[17px] font-bold tabular-nums ${tone.text}`}>{Math.round(score)}</span>
      </div>
    </div>
  );
}

function breakdownEntries(clip: Clip): { key: string; label: string; value: number }[] {
  const scores = clip.score_breakdown?.scores || {};
  const labels: Record<string, string> = {
    hook: "Hook strength",
    entertainment: "Entertainment",
    emotional: "Emotional intensity",
    unexpected: "Unexpectedness",
    shareable: "Shareability",
    context: "Context independence",
    quality: "Audio & visual quality",
  };
  return Object.entries(scores)
    .map(([key, value]) => ({ key, label: labels[key] || key, value: Number(value) || 0 }))
    .sort((a, b) => b.value - a.value);
}

export default function ResultsPage() {
  const params = useParams<{ id: string }>();
  const jobId = params?.id || "";
  const router = useRouter();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [activeClip, setActiveClip] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [feedbackProfile, setFeedbackProfile] = useState<unknown>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    api
      .getJob(jobId)
      .then((data) => {
        if (cancelled) return;
        setJob(data.job);
        if (data.job.clips?.length) setActiveClip(data.job.clips[0].id);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err : new ApiError("Could not load results."));
      });
    return () => {
      cancelled = true;
    };
  }, [jobId]);

  const refresh = async () => {
    try {
      const data = await api.getJob(jobId);
      setJob(data.job);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not refresh."));
    }
  };

  const handleFeedback = async (clip: Clip, action: "keep" | "discard") => {
    setBusy(clip.id);
    try {
      const result = await api.feedback(clip.id, action);
      setJob((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          clips: prev.clips.map((c) => (c.id === clip.id ? result.clip : c)),
        };
      });
      setFeedbackProfile(result.feedback);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not save feedback."));
    } finally {
      setBusy(null);
    }
  };

  const handleDownload = async (clip: Clip) => {
    setBusy(clip.id);
    try {
      await api.feedback(clip.id, "download");
      window.location.href = clipDownloadUrl(jobId, clip.id);
    } catch {
      window.location.href = clipDownloadUrl(jobId, clip.id);
    } finally {
      window.setTimeout(() => setBusy(null), 800);
    }
  };

  const handleOpenFolder = async (clipId?: string) => {
    try {
      await api.openFolder(jobId, clipId);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not open the folder."));
    }
  };

  const handleRegenerate = async () => {
    if (!job) return;
    setRegenerating(true);
    try {
      const data = await api.regenerateJob(job.id, job.options || {}, true);
      router.push(`/jobs/${data.job.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not regenerate."));
      setRegenerating(false);
    }
  };

  const copyCaption = async (clip: Clip) => {
    const text = `${clip.title}\n\n${clip.description}\n\n${clip.hashtags.join(" ")}`;
    const ok = await copyText(text);
    if (ok) {
      setCopied(clip.id);
      window.setTimeout(() => setCopied(null), 1800);
    }
  };

  if (!job && !error) {
    return (
      <div className="mx-auto max-w-6xl">
        <div className="panel animate-pulse p-8">
          <div className="h-6 w-56 rounded bg-white/[0.07]" />
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-64 rounded-2xl bg-white/[0.05]" />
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
  const clips = j.clips || [];
  const current = clips.find((c) => c.id === activeClip) || clips[0];
  const media = j.metadata?.media || j.summary?.media || {};
  const title = j.source_title || (j.source_type === "upload" ? j.original_filename : j.source_value) || "Untitled video";

  return (
    <div className="mx-auto max-w-6xl">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-zinc-400 transition-colors hover:text-zinc-100">
          <ArrowLeft className="h-4 w-4" /> Dashboard
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={j.status} />
          <button type="button" onClick={refresh} className="btn btn-ghost !px-2.5 !py-2" title="Refresh">
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="panel p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="eyebrow">{j.content_type_label || "Video analysis"}</p>
            <h1 className="mt-1.5 text-balance text-2xl font-semibold tracking-tight text-white sm:text-3xl">{title}</h1>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-500">
              {media.duration ? <span>{formatDuration(media.duration)}</span> : null}
              {media.width && media.height ? <span>{media.width}×{media.height}</span> : null}
              {clips.length ? <span>{clips.length} clip{clips.length === 1 ? "" : "s"} created</span> : null}
              {typeof j.summary?.total_seconds === "number" ? <span>{formatDuration(j.summary.total_seconds)} processing</span> : null}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <a href={zipDownloadUrl(jobId)} className="btn btn-primary !py-2 !text-xs" download>
              <Download className="h-3.5 w-3.5" /> Download all (ZIP)
            </a>
            <button type="button" onClick={() => handleOpenFolder()} className="btn btn-secondary !py-2 !text-xs">
              <FolderOpen className="h-3.5 w-3.5" /> Open folder
            </button>
            <button type="button" onClick={handleRegenerate} disabled={regenerating} className="btn btn-ghost !py-2 !text-xs">
              {regenerating ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />}
              Regenerate
            </button>
          </div>
        </div>

        {j.summary?.warnings && j.summary.warnings.length > 0 ? (
          <div className="mt-5 rounded-2xl border border-amber-400/20 bg-amber-500/[0.06] p-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-amber-300/80">Notes from this run</p>
            <ul className="mt-2 space-y-1">
              {j.summary.warnings.map((w, i) => (
                <li key={i} className="text-[12px] leading-relaxed text-amber-100/80">• {w}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {j.summary?.llm && (j.summary.llm as any)?.available === false ? (
          <div className="mt-4 rounded-2xl border border-sky-400/20 bg-sky-500/[0.06] p-4 text-[12px] leading-relaxed text-sky-100/80">
            Local LLM was not available, so titles, captions and scores use the built-in rule-based analysis. Install Ollama and pull a model to enable richer context understanding.
          </div>
        ) : null}

        {clips.length === 0 ? (
          <div className="mt-8 rounded-2xl border border-white/[0.08] bg-white/[0.03] p-10 text-center">
            <p className="text-base font-semibold text-white">No clips passed the score threshold</p>
            <p className="mt-2 text-sm text-zinc-400">
              ClipForge AI only keeps moments that are genuinely strong. Try lowering the minimum viral score in Settings, or regenerate with different options.
            </p>
            <button type="button" onClick={handleRegenerate} className="btn btn-secondary mt-5">
              <RotateCcw className="h-4 w-4" /> Regenerate
            </button>
          </div>
        ) : null}
      </div>

      {clips.length > 0 ? (
        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          {/* Clip list */}
          <div className="space-y-3">
            <p className="eyebrow">Clips</p>
            {clips.map((clip, index) => {
              const active = clip.id === current?.id;
              const tone = scoreTone(clip.score);
              return (
                <button
                  type="button"
                  key={clip.id}
                  onClick={() => setActiveClip(clip.id)}
                  className={classNames(
                    "panel w-full p-4 text-left transition-all",
                    active
                      ? "border-violet-400/40 bg-violet-500/[0.07] shadow-[0_0_0_1px_rgba(124,92,255,0.25)]"
                      : "hover:border-white/[0.16]",
                  )}
                >
                  <div className="flex items-start gap-3">
                    <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-white/[0.08] bg-white/[0.04] text-[12px] font-bold text-zinc-300">
                      {index + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[14px] font-semibold text-white">{clip.title || `Clip ${index + 1}`}</p>
                      <p className="mt-0.5 text-[11px] text-zinc-500">
                        {formatClipLength(clip.duration)} · {clip.start_time.toFixed(1)}s – {clip.end_time.toFixed(1)}s · {clip.width}×{clip.height}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        <span className={`chip ${tone.bg} ${tone.text}`}>{tone.label} {Math.round(clip.score)}</span>
                        {clip.category_label ? <span className="chip">{clip.category_label}</span> : null}
                        {clip.feedback === "keep" ? (
                          <span className="chip text-emerald-300">Kept</span>
                        ) : clip.feedback === "discard" ? (
                          <span className="chip text-rose-300">Discarded</span>
                        ) : null}
                      </div>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Detail pane */}
          {current ? (
            <div className="panel overflow-hidden p-0">
              <div className="relative aspect-[9/16] max-h-[560px] w-full bg-black/60">
                <video
                  ref={videoRef}
                  key={current.id}
                  src={clipStreamUrl(jobId, current.id)}
                  controls
                  playsInline
                  className="h-full w-full object-contain"
                  preload="metadata"
                />
              </div>
              <div className="space-y-5 p-5 sm:p-6">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <h2 className="text-lg font-semibold tracking-tight text-white">{current.title}</h2>
                    <p className="mt-1 text-[13px] leading-relaxed text-zinc-400">{current.description}</p>
                  </div>
                  <ScoreRing score={current.score} />
                </div>

                {current.transcript ? (
                  <div className="rounded-2xl border border-white/[0.06] bg-white/[0.025] p-4">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">Transcript</p>
                    <p className="mt-1.5 text-[13px] leading-relaxed text-zinc-300">{current.transcript}</p>
                  </div>
                ) : null}

                {current.hashtags?.length ? (
                  <div className="flex flex-wrap gap-1.5">
                    {current.hashtags.map((tag) => (
                      <span key={tag} className="chip text-violet-200">
                        <Hash className="h-3 w-3" /> {tag.replace(/^#/, "")}
                      </span>
                    ))}
                  </div>
                ) : null}

                {/* Score breakdown */}
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">Score breakdown</p>
                  <div className="mt-2 space-y-2">
                    {breakdownEntries(current).map((entry) => (
                      <div key={entry.key}>
                        <div className="mb-1 flex items-center justify-between text-[12px]">
                          <span className="text-zinc-300">{entry.label}</span>
                          <span className="tabular-nums text-zinc-400">{Math.round(entry.value)}</span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400"
                            style={{ width: `${Math.max(2, Math.min(100, entry.value))}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                  {typeof current.score_breakdown?.feedback_adjustment === "number" &&
                  current.score_breakdown.feedback_adjustment !== 0 ? (
                    <p className="mt-2 text-[11px] text-zinc-500">
                      Adjusted by {current.score_breakdown.feedback_adjustment > 0 ? "+" : ""}
                      {current.score_breakdown.feedback_adjustment.toFixed(1)} from your past feedback.
                    </p>
                  ) : null}
                </div>

                {current.reason ? (
                  <p className="text-[12px] leading-relaxed text-zinc-500">
                    <span className="font-semibold text-zinc-400">Why this moment: </span>
                    {current.reason}
                  </p>
                ) : null}

                {/* Actions */}
                <div className="flex flex-wrap gap-2 border-t border-white/[0.06] pt-4">
                  <button
                    type="button"
                    onClick={() => handleDownload(current)}
                    disabled={busy === current.id}
                    className="btn btn-primary !py-2 !text-xs"
                  >
                    <Download className="h-3.5 w-3.5" /> Download MP4
                  </button>
                  <button
                    type="button"
                    onClick={() => copyCaption(current)}
                    className="btn btn-secondary !py-2 !text-xs"
                  >
                    <ClipboardCopy className="h-3.5 w-3.5" /> {copied === current.id ? "Copied" : "Copy caption"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleFeedback(current, "keep")}
                    disabled={busy === current.id}
                    className={classNames(
                      "btn !py-2 !text-xs",
                      current.feedback === "keep" ? "btn-primary" : "btn-ghost",
                    )}
                  >
                    <ThumbsUp className="h-3.5 w-3.5" /> Keep
                  </button>
                  <button
                    type="button"
                    onClick={() => handleFeedback(current, "discard")}
                    disabled={busy === current.id}
                    className={classNames(
                      "btn !py-2 !text-xs",
                      current.feedback === "discard" ? "bg-rose-500/20 text-rose-200" : "btn-ghost",
                    )}
                  >
                    <ThumbsDown className="h-3.5 w-3.5" /> Discard
                  </button>
                  <button
                    type="button"
                    onClick={() => handleOpenFolder(current.id)}
                    className="btn btn-ghost !py-2 !text-xs"
                  >
                    <FolderOpen className="h-3.5 w-3.5" /> Folder
                  </button>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {error ? (
        <AnimatePresence>
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="mt-4 flex items-start gap-3 rounded-2xl border border-rose-400/20 bg-rose-500/[0.07] p-4"
          >
            <X className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
            <div className="min-w-0 flex-1 text-sm">
              <p className="font-semibold text-rose-100">{error.title}</p>
              <p className="mt-0.5 leading-relaxed text-rose-100/80">{error.message}</p>
              {error.hint ? <p className="mt-1.5 text-xs leading-relaxed text-rose-200/65">{error.hint}</p> : null}
            </div>
            <button type="button" onClick={() => setError(null)} className="rounded-lg p-1 text-rose-300/70 hover:bg-white/5 hover:text-rose-100" aria-label="Dismiss">
              <X className="h-4 w-4" />
            </button>
          </motion.div>
        </AnimatePresence>
      ) : null}
    </div>
  );
}