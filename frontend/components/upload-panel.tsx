"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  ArrowRight,
  Captions,
  Crop,
  FileVideo,
  Link2,
  Loader2,
  MonitorPlay,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { ApiError, api, uploadVideo } from "@/lib/api";
import type { JobOptions, SettingsPayload } from "@/lib/types";
import { formatBytes } from "@/lib/format";

const ALLOWED_EXTENSIONS = [".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg", ".ts"];

const FALLBACK_OPTIONS: SettingsPayload["options"] = {
  whisper_models: ["tiny", "base", "small", "medium", "large-v3"],
  quality_presets: ["fast", "balanced", "quality"],
  devices: ["auto", "cpu", "cuda"],
  subtitle_styles: [
    { id: "bold_creator", label: "Bold creator" },
    { id: "classic_white", label: "Classic white" },
    { id: "keyword_highlight", label: "Highlighted keywords" },
    { id: "minimal_professional", label: "Minimal professional" },
    { id: "dynamic_word", label: "Dynamic word-by-word" },
  ],
  export_modes: [
    { id: "vertical_1080", label: "1080p vertical (9:16)" },
    { id: "vertical_720", label: "720p vertical (9:16)" },
    { id: "original_aspect", label: "Original aspect ratio" },
    { id: "landscape_1080", label: "1080p landscape (16:9)" },
  ],
  weight_labels: {},
};

const FALLBACK_SETTINGS: Record<string, unknown> = {
  whisper_model: "base",
  processing_quality: "balanced",
  max_clips: 4,
  min_viral_score: 42,
  export_mode: "vertical_1080",
  subtitle_style: "bold_creator",
  captions_enabled: true,
  remove_silence: true,
  zoom_effect: true,
  llm_enabled: true,
  max_video_gb: 8,
};

const PLATFORMS = ["YouTube", "Twitch", "Kick", "Direct video link"];

export function UploadPanel() {
  const router = useRouter();
  const [mode, setMode] = useState<"url" | "upload">("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [payload, setPayload] = useState<SettingsPayload | null>(null);
  const [quick, setQuick] = useState<Record<string, unknown>>(FALLBACK_SETTINGS);
  const [submitting, setSubmitting] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const [error, setError] = useState<ApiError | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [touched, setTouched] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getSettings()
      .then((data) => {
        if (cancelled) return;
        setPayload(data);
        setQuick({ ...FALLBACK_SETTINGS, ...data.settings });
        setTouched(false);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err : new ApiError("Could not load settings."));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const options = payload?.options || FALLBACK_OPTIONS;
  const maxVideoGb = Number(quick.max_video_gb) || 8;

  const pickFile = useCallback((next: File | null) => {
    setError(null);
    if (!next) {
      setFile(null);
      return;
    }
    const lower = next.name.toLowerCase();
    const ext = ALLOWED_EXTENSIONS.find((item) => lower.endsWith(item));
    if (!ext) {
      setError(
        new ApiError("This file type is not supported.", {
          title: "Unsupported video file",
          hint: "Choose an MP4, MOV, MKV, WebM, AVI, M4V, MPEG or TS video.",
        }),
      );
      return;
    }
    if (next.size === 0) {
      setError(new ApiError("The selected file is empty.", { title: "Empty file", hint: "Choose a video that contains picture data." }));
      return;
    }
    if (next.size > maxVideoGb * 1024 ** 3) {
      setError(
        new ApiError(`This file is larger than the ${maxVideoGb} GB upload limit.`, {
          title: "File is too large",
          hint: "Raise the video size limit in Settings, or choose a shorter or compressed file.",
        }),
      );
      return;
    }
    setFile(next);
  }, [maxVideoGb]);

  const buildOptions = (): JobOptions => {
    const keys = ["whisper_model", "processing_quality", "max_clips", "min_viral_score", "export_mode", "subtitle_style", "captions_enabled", "remove_silence", "zoom_effect", "llm_enabled"];
    const result: JobOptions = {};
    for (const key of keys) {
      if (quick[key] !== undefined && quick[key] !== null) result[key] = quick[key];
    }
    return result;
  };

  const submit = async () => {
    setError(null);
    if (mode === "url") {
      const clean = url.trim();
      if (!/^https?:\/\/[^\s/]+/i.test(clean)) {
        setError(
          new ApiError("Enter a full public video link that starts with http:// or https://.", {
            title: "That link does not look right",
            hint: "Example: https://www.youtube.com/watch?v=...",
          }),
        );
        return;
      }
      setSubmitting(true);
      try {
        const data = await api.createUrlJob(clean, buildOptions());
        router.push(`/jobs/${data.job.id}`);
      } catch (err) {
        setError(err instanceof ApiError ? err : new ApiError("Could not start this job."));
        setSubmitting(false);
      }
      return;
    }
    if (!file) {
      setError(new ApiError("Choose a video file first.", { title: "No video selected", hint: "Click the upload area or drop a video into it." }));
      return;
    }
    setSubmitting(true);
    setUploadPercent(0);
    try {
      const data = await uploadVideo(file, buildOptions(), setUploadPercent);
      router.push(`/jobs/${data.job.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Upload failed. Try again."));
      setSubmitting(false);
    }
  };

  return (
    <div id="new-job" className="panel relative overflow-hidden p-5 sm:p-7">
      <div className="pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-violet-600/20 blur-3xl" />
      <div className="relative">
        <div className="mb-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-white sm:text-xl">Create a new clip job</h2>
            <p className="mt-1 text-sm text-zinc-400">Paste a public video link or upload a file. Processing runs on the ClipForge AI server.</p>
          </div>
          <div className="inline-flex w-fit rounded-xl border border-white/[0.08] bg-black/25 p-1">
            {([
              { id: "url", label: "Video link", icon: Link2 },
              { id: "upload", label: "Upload file", icon: UploadCloud },
            ] as const).map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setMode(tab.id);
                    setError(null);
                  }}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-[13px] font-semibold transition-all ${
                    mode === tab.id ? "bg-white/[0.1] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]" : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  <Icon className="h-4 w-4" /> {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        <AnimatePresence mode="wait" initial={false}>
          {mode === "url" ? (
            <motion.div
              key="url"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.18 }}
            >
              <div className="flex flex-col gap-2.5 sm:flex-row">
                <div className="relative flex-1">
                  <Link2 className="pointer-events-none absolute left-4 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-zinc-500" />
                  <input
                    type="url"
                    inputMode="url"
                    value={url}
                    onChange={(event) => setUrl(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && !submitting) submit();
                    }}
                    placeholder="https://www.youtube.com/watch?v=..."
                    className="input !py-3.5 !pl-11 !text-[15px]"
                    aria-label="Public video URL"
                    disabled={submitting}
                  />
                </div>
                <button type="button" onClick={submit} disabled={submitting || !url.trim()} className="btn btn-primary !px-6 !py-3.5 !text-[15px]">
                  {submitting ? <Loader2 className="h-[18px] w-[18px] animate-spin" /> : <Sparkles className="h-[18px] w-[18px]" />}
                  {submitting ? "Starting…" : "Find best moments"}
                </button>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <span className="text-xs text-zinc-500">Works with public links from</span>
                {PLATFORMS.map((platform) => (
                  <span key={platform} className="chip text-[11px]">{platform}</span>
                ))}
              </div>
              <p className="mt-2.5 flex items-start gap-1.5 text-xs leading-relaxed text-zinc-500">
                <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400/80" />
                Public access only. Private, paid, members-only or DRM-protected videos are not supported. If a link fails, upload the video file instead.
              </p>
            </motion.div>
          ) : (
            <motion.div
              key="upload"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.18 }}
            >
              <div
                role="button"
                tabIndex={0}
                onClick={() => !submitting && inputRef.current?.click()}
                onKeyDown={(event) => {
                  if ((event.key === "Enter" || event.key === " ") && !submitting) inputRef.current?.click();
                }}
                onDragOver={(event) => {
                  event.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(event) => {
                  event.preventDefault();
                  setDragOver(false);
                  if (!submitting) pickFile(event.dataTransfer.files?.[0] || null);
                }}
                className={`relative flex min-h-[172px] cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed px-4 py-6 text-center transition-all ${
                  dragOver
                    ? "border-violet-400/80 bg-violet-500/10"
                    : "border-white/[0.14] bg-black/20 hover:border-violet-400/45 hover:bg-white/[0.025]"
                }`}
              >
                <input
                  ref={inputRef}
                  type="file"
                  accept={ALLOWED_EXTENSIONS.join(",")}
                  className="hidden"
                  onChange={(event) => {
                    pickFile(event.target.files?.[0] || null);
                    event.target.value = "";
                  }}
                />
                {file ? (
                  <>
                    <span className="grid h-12 w-12 place-items-center rounded-2xl bg-violet-500/15 text-violet-300">
                      <FileVideo className="h-6 w-6" />
                    </span>
                    <p className="mt-3 max-w-full truncate text-[15px] font-semibold text-white">{file.name}</p>
                    <p className="mt-1 text-xs text-zinc-400">{formatBytes(file.size)} · ready to upload</p>
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        pickFile(null);
                      }}
                      className="btn btn-ghost mt-2 !px-2.5 !py-1.5 !text-xs"
                      disabled={submitting}
                    >
                      <X className="h-3.5 w-3.5" /> Choose another file
                    </button>
                  </>
                ) : (
                  <>
                    <span className="grid h-12 w-12 place-items-center rounded-2xl bg-white/[0.05] text-violet-300">
                      <UploadCloud className="h-6 w-6" />
                    </span>
                    <p className="mt-3 text-[15px] font-semibold text-white">Drop a video here, or click to browse</p>
                    <p className="mt-1 text-xs text-zinc-400">MP4, MOV, MKV, WebM, AVI, M4V, MPEG, TS · up to {maxVideoGb} GB</p>
                  </>
                )}
              </div>
              {submitting ? (
                <div className="mt-4">
                  <div className="mb-1.5 flex items-center justify-between text-xs text-zinc-300">
                    <span>{uploadPercent >= 100 ? "Upload complete. Starting analysis…" : "Uploading video to the server"}</span>
                    <span className="font-semibold text-violet-200">{uploadPercent}%</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.07]">
                    <div className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400 transition-[width] duration-200" style={{ width: `${Math.max(3, uploadPercent)}%` }} />
                  </div>
                </div>
              ) : null}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Quick output settings */}
        <div className="mt-6 border-t border-white/[0.06] pt-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <QuickSelect
              icon={<Crop className="h-4 w-4" />}
              label="Export format"
              value={String(quick.export_mode)}
              onChange={(value) => setQuick((prev) => ({ ...prev, export_mode: value }))}
              options={options.export_modes.map((item) => ({ value: item.id, label: item.label }))}
            />
            <QuickSelect
              icon={<Captions className="h-4 w-4" />}
              label="Caption style"
              value={String(quick.subtitle_style)}
              onChange={(value) => setQuick((prev) => ({ ...prev, subtitle_style: value }))}
              options={options.subtitle_styles.map((item) => ({ value: item.id, label: item.label }))}
              extra={
                <label className="mt-2.5 flex cursor-pointer items-center gap-2 border-t border-white/[0.06] pt-2.5">
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 accent-violet-500"
                    checked={quick.captions_enabled !== false}
                    onChange={(event) => setQuick((prev) => ({ ...prev, captions_enabled: event.target.checked }))}
                  />
                  <span className="text-[11px] font-medium text-zinc-300">Add Captions to Clips</span>
                </label>
              }
            />
            <QuickSelect
              icon={<MonitorPlay className="h-4 w-4" />}
              label="Max clips"
              value={String(quick.max_clips)}
              onChange={(value) => setQuick((prev) => ({ ...prev, max_clips: Number(value) }))}
              options={[1, 2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `${n} ${n === 1 ? "clip" : "clips"}` }))}
            />
            <QuickSelect
              icon={<Sparkles className="h-4 w-4" />}
              label="Speed preset"
              value={String(quick.processing_quality)}
              onChange={(value) => setQuick((prev) => ({ ...prev, processing_quality: value }))}
              options={[
                { value: "fast", label: "Fast" },
                { value: "balanced", label: "Balanced" },
                { value: "quality", label: "Quality" },
              ]}
            />
          </div>

          <button
            type="button"
            onClick={() => setShowAdvanced((value) => !value)}
            className="mt-3 text-xs font-medium text-violet-300 transition-colors hover:text-violet-100"
          >
            {showAdvanced ? "Hide advanced options" : "Advanced options for this job"}
          </button>

          <AnimatePresence initial={false}>
            {showAdvanced ? (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden"
              >
                <div className="mt-4 grid grid-cols-1 gap-4 rounded-2xl border border-white/[0.07] bg-black/20 p-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <label className="label" htmlFor="job-model">Speech model</label>
                    <select id="job-model" className="input" value={String(quick.whisper_model)} onChange={(event) => setQuick((prev) => ({ ...prev, whisper_model: event.target.value }))}>
                      {options.whisper_models.map((model) => (
                        <option key={model} value={model}>{model}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="job-score">Minimum score: {String(quick.min_viral_score)}</label>
                    <input
                      id="job-score"
                      type="range"
                      min={20}
                      max={85}
                      step={1}
                      value={Number(quick.min_viral_score) || 42}
                      onChange={(event) => setQuick((prev) => ({ ...prev, min_viral_score: Number(event.target.value) }))}
                      className="range mt-3"
                    />
                  </div>
                  <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-3">
                    <span>
                      <span className="block text-sm font-medium text-zinc-200">Tighten silences</span>
                      <span className="block text-[11px] text-zinc-500">Cut dead air between lines</span>
                    </span>
                    <input type="checkbox" className="h-4 w-4 accent-violet-500" checked={Boolean(quick.remove_silence)} onChange={(event) => setQuick((prev) => ({ ...prev, remove_silence: event.target.checked }))} />
                  </label>
                  <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] px-3.5 py-3">
                    <span>
                      <span className="block text-sm font-medium text-zinc-200">Zooms and motion</span>
                      <span className="block text-[11px] text-zinc-500">Gentle punch-ins on key words</span>
                    </span>
                    <input type="checkbox" className="h-4 w-4 accent-violet-500" checked={Boolean(quick.zoom_effect)} onChange={(event) => setQuick((prev) => ({ ...prev, zoom_effect: event.target.checked }))} />
                  </label>
                </div>
              </motion.div>
            ) : null}
          </AnimatePresence>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-zinc-500">
              {mode === "upload" && file
                ? `Selected: ${file.name} (${formatBytes(file.size)})`
                : "Only the options you change here apply to this job. Saved defaults stay the same."}
            </p>
            {mode === "upload" ? (
              <button type="button" onClick={submit} disabled={submitting || !file} className="btn btn-primary !px-6 !py-3">
                {submitting ? <Loader2 className="h-[18px] w-[18px] animate-spin" /> : <Sparkles className="h-[18px] w-[18px]" />}
                {submitting ? (uploadPercent >= 100 ? "Starting analysis…" : "Uploading…") : "Upload & find best moments"}
                {!submitting ? <ArrowRight className="h-4 w-4" /> : null}
              </button>
            ) : null}
          </div>
        </div>

        <AnimatePresence>
          {error ? (
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="mt-4 flex items-start gap-3 rounded-2xl border border-rose-400/20 bg-rose-500/[0.07] p-4"
              role="alert"
            >
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-semibold text-rose-100">{error.title}</p>
                <p className="mt-0.5 leading-relaxed text-rose-100/80">{error.message}</p>
                {error.hint ? <p className="mt-1.5 text-xs leading-relaxed text-rose-200/65">{error.hint}</p> : null}
                {error.details ? (
                  <details className="mt-2 text-xs text-rose-200/55">
                    <summary className="cursor-pointer select-none">Technical details</summary>
                    <pre className="mt-1 max-h-36 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px]">{error.details}</pre>
                  </details>
                ) : null}
              </div>
              <button type="button" onClick={() => setError(null)} className="rounded-lg p-1 text-rose-300/70 hover:bg-white/5 hover:text-rose-100" aria-label="Dismiss error">
                <X className="h-4 w-4" />
              </button>
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>
    </div>
  );
}

function QuickSelect({
  icon,
  label,
  value,
  onChange,
  options,
  extra,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  extra?: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-white/[0.022] p-3.5">
      <div className="mb-2 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
        <span className="text-violet-300/90">{icon}</span>
        {label}
      </div>
      <select value={value} onChange={(event) => onChange(event.target.value)} className="input !border-transparent !bg-transparent !px-0 !py-0 !text-sm !font-semibold focus:!border-transparent focus:!shadow-none">
        {options.map((option) => (
          <option key={option.value} value={option.value} className="bg-zinc-900">
            {option.label}
          </option>
        ))}
      </select>
      {extra}
    </div>
  );
}

