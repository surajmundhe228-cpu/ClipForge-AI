"use client";

import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { RefreshCw, Save, SlidersHorizontal, RotateCcw } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import type { SettingsPayload } from "@/lib/types";
import { classNames } from "@/lib/format";

const WEIGHT_KEYS = ["hook", "entertainment", "emotional", "unexpected", "shareable", "context", "quality"];

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <section className="panel p-5 sm:p-6">
      <div className="mb-4">
        <h2 className="text-[15px] font-semibold text-white">{title}</h2>
        {description ? <p className="mt-1 text-[12px] leading-relaxed text-zinc-500">{description}</p> : null}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">{children}</div>
    </section>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint ? <span className="mt-1 block text-[11px] leading-relaxed text-zinc-500">{hint}</span> : null}
    </label>
  );
}

export default function SettingsPage() {
  const [payload, setPayload] = useState<SettingsPayload | null>(null);
  const [settings, setSettings] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    api
      .getSettings()
      .then((data) => {
        if (cancelled) return;
        setPayload(data);
        setSettings({ ...data.defaults, ...data.settings });
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err : new ApiError("Could not load settings."));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const update = (key: string, value: unknown) => {
    setSettings((prev) => (prev ? { ...prev, [key]: value } : prev));
  };

  const updateWeight = (key: string, value: number) => {
    setSettings((prev) => {
      if (!prev) return prev;
      const weights = { ...(prev.weights as Record<string, number>) };
      weights[key] = value;
      return { ...prev, weights };
    });
  };

  const save = async () => {
    if (!settings) return;
    setSaving(true);
    setError(null);
    try {
      const data = await api.saveSettings(settings);
      setPayload(data);
      setSettings({ ...data.defaults, ...data.settings });
      setSavedAt(Date.now());
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Could not save settings."));
    } finally {
      setSaving(false);
    }
  };

  const reset = () => {
    if (payload) setSettings({ ...payload.defaults });
  };

  const weights = (settings?.weights as Record<string, number>) || {};
  const weightTotal = WEIGHT_KEYS.reduce((sum, key) => sum + (Number(weights[key]) || 0), 0);
  const options = payload?.options;
  const caps = payload?.capabilities;

  if (loading) {
    return (
      <div className="mx-auto max-w-4xl">
        <div className="panel animate-pulse p-8">
          <div className="h-6 w-48 rounded bg-white/[0.07]" />
          <div className="mt-6 space-y-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-24 rounded-2xl bg-white/[0.05]" />
            ))}
          </div>
        </div>
      </div>
    );
  }

  if (!settings) {
    return (
      <div className="mx-auto max-w-4xl">
        <div className="panel p-8 text-center">
          <p className="text-base font-semibold text-white">{error?.title || "Could not load settings"}</p>
          <p className="mt-2 text-sm text-zinc-400">{error?.message}</p>
          <button type="button" onClick={() => window.location.reload()} className="btn btn-secondary mt-6">
            <RefreshCw className="h-4 w-4" /> Retry
          </button>
        </div>
      </div>
    );
  }

  const subtitleStyles = options?.subtitle_styles || [];
  const exportModes = options?.export_modes || [];
  const qualityPresets = options?.quality_presets || [];
  const devices = options?.devices || [];
  const whisperModels = options?.whisper_models || [];

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Configuration</p>
          <h1 className="mt-1.5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">Settings</h1>
          <p className="mt-1.5 text-sm text-zinc-400">
            Tune processing, output, local AI and storage. Changes apply to future jobs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={reset} className="btn btn-ghost !py-2 !text-xs">
            <RotateCcw className="h-3.5 w-3.5" /> Reset to defaults
          </button>
          <button type="button" onClick={save} disabled={saving} className="btn btn-primary !py-2 !text-xs">
            {saving ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            {savedAt && Date.now() - savedAt < 2500 ? "Saved" : "Save changes"}
          </button>
        </div>
      </div>

      {error ? (
        <div className="panel mb-5 p-4 text-sm text-rose-200">
          <p className="font-semibold">{error.title}</p>
          <p className="mt-1 text-rose-200/75">{error.message}</p>
        </div>
      ) : null}

      <div className="space-y-5">
        <Section title="Processing" description="Transcription and candidate selection.">
          <Field label="Whisper model" hint="Larger models are slower but more accurate.">
            <select
              value={String(settings.whisper_model || "base")}
              onChange={(e) => update("whisper_model", e.target.value)}
              className="input"
            >
              {whisperModels.map((m) => (
                <option key={m} value={m} className="bg-zinc-900">
                  {m}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Compute device" hint="Auto picks GPU when available.">
            <select
              value={String(settings.compute_device || "auto")}
              onChange={(e) => update("compute_device", e.target.value)}
              className="input"
            >
              {devices.map((d) => (
                <option key={d} value={d} className="bg-zinc-900">
                  {d}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Processing quality" hint="Quality uses more frames and slower analysis.">
            <select
              value={String(settings.processing_quality || "balanced")}
              onChange={(e) => update("processing_quality", e.target.value)}
              className="input"
            >
              {qualityPresets.map((q) => (
                <option key={q} value={q} className="bg-zinc-900">
                  {q}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Subtitle style">
            <select
              value={String(settings.subtitle_style || "bold_creator")}
              onChange={(e) => update("subtitle_style", e.target.value)}
              className="input"
            >
              {subtitleStyles.map((s: any) => (
                <option key={s.id} value={s.id} className="bg-zinc-900">
                  {s.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Add Captions to Clips" hint="Turn off to export clips without burned-in subtitles.">
            <Toggle value={settings.captions_enabled !== false} onChange={(v) => update("captions_enabled", v)} />
          </Field>
          <Field label="Max clips" hint="ClipForge AI still returns fewer when fewer strong moments exist.">
            <input
              type="number"
              min={1}
              max={8}
              value={Number(settings.max_clips || 4)}
              onChange={(e) => update("max_clips", Number(e.target.value))}
              className="input"
            />
          </Field>
          <Field label="Minimum viral score" hint="Moments below this score are skipped.">
            <input
              type="number"
              min={0}
              max={100}
              step={1}
              value={Number(settings.min_viral_score || 42)}
              onChange={(e) => update("min_viral_score", Number(e.target.value))}
              className="input"
            />
          </Field>
          <Field label="Min clip duration (s)">
            <input
              type="number"
              min={5}
              max={60}
              step={1}
              value={Number(settings.min_duration || 12)}
              onChange={(e) => update("min_duration", Number(e.target.value))}
              className="input"
            />
          </Field>
          <Field label="Max clip duration (s)">
            <input
              type="number"
              min={15}
              max={120}
              step={1}
              value={Number(settings.max_duration || 75)}
              onChange={(e) => update("max_duration", Number(e.target.value))}
              className="input"
            />
          </Field>
          <Field label="Remove silence" hint="Tightens pacing by cutting long pauses.">
            <Toggle value={Boolean(settings.remove_silence)} onChange={(v) => update("remove_silence", v)} />
          </Field>
          <Field label="Zoom effect" hint="Subtle punch-in on key words.">
            <Toggle value={Boolean(settings.zoom_effect)} onChange={(v) => update("zoom_effect", v)} />
          </Field>
        </Section>

        <Section title="Output" description="Export format and file handling.">
          <Field label="Export mode">
            <select
              value={String(settings.export_mode || "vertical_1080")}
              onChange={(e) => update("export_mode", e.target.value)}
              className="input"
            >
              {exportModes.map((m: any) => (
                <option key={m.id} value={m.id} className="bg-zinc-900">
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Max upload size (GB)">
            <input
              type="number"
              min={0.5}
              max={64}
              step={0.5}
              value={Number(settings.max_video_gb || 8)}
              onChange={(e) => update("max_video_gb", Number(e.target.value))}
              className="input"
            />
          </Field>
          <Field label="Keep temp files" hint="Useful for debugging.">
            <Toggle value={Boolean(settings.keep_temp)} onChange={(v) => update("keep_temp", v)} />
          </Field>
          <Field label="Use past feedback" hint="Adjusts scores using your keep/discard history.">
            <Toggle value={Boolean(settings.use_feedback)} onChange={(v) => update("use_feedback", v)} />
          </Field>
        </Section>

        <Section title="Local AI" description="Optional Ollama and audio classifier.">
          <Field label="Enable local LLM" hint="Uses Ollama for titles and context.">
            <Toggle value={Boolean(settings.llm_enabled)} onChange={(v) => update("llm_enabled", v)} />
          </Field>
          <Field label="Ollama URL">
            <input
              type="text"
              value={String(settings.ollama_url || "")}
              onChange={(e) => update("ollama_url", e.target.value)}
              className="input"
            />
          </Field>
          <Field label="Ollama model">
            <input
              type="text"
              value={String(settings.ollama_model || "")}
              onChange={(e) => update("ollama_model", e.target.value)}
              className="input"
            />
          </Field>
          <Field label="LLM candidates" hint="How many moments the LLM reviews.">
            <input
              type="number"
              min={1}
              max={12}
              value={Number(settings.llm_max_candidates || 6)}
              onChange={(e) => update("llm_max_candidates", Number(e.target.value))}
              className="input"
            />
          </Field>
          <Field label="Audio classifier (optional)" hint="Requires transformers; off by default.">
            <Toggle value={Boolean(settings.audio_classifier_enabled)} onChange={(v) => update("audio_classifier_enabled", v)} />
          </Field>
          <Field label="Diarization (optional)" hint="Requires pyannote + HF token.">
            <Toggle value={Boolean(settings.diarization_enabled)} onChange={(v) => update("diarization_enabled", v)} />
          </Field>
        </Section>

        <Section title="Score weights" description="Weights must sum to 100. These control how moments are ranked.">
          <div className="sm:col-span-2">
            <div className="mb-3 flex items-center justify-between text-xs">
              <span className="text-zinc-400">Total</span>
              <span
                className={classNames(
                  "font-semibold tabular-nums",
                  weightTotal === 100 ? "text-emerald-300" : "text-amber-300",
                )}
              >
                {weightTotal} / 100
              </span>
            </div>
            <div className="space-y-3">
              {WEIGHT_KEYS.map((key) => {
                const label = payload?.options?.weight_labels?.[key] || key;
                const value = Number(weights[key] ?? 0);
                return (
                  <div key={key}>
                    <div className="mb-1 flex items-center justify-between text-[12px]">
                      <span className="text-zinc-300">{label}</span>
                      <span className="tabular-nums text-zinc-400">{value}</span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={40}
                      step={1}
                      value={value}
                      onChange={(e) => updateWeight(key, Number(e.target.value))}
                      className="range"
                    />
                  </div>
                );
              })}
            </div>
          </div>
        </Section>

        <Section title="Capabilities" description="What is installed on this computer.">
          <div className="sm:col-span-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <CapCard label="FFmpeg" value={typeof caps?.ffmpeg === "object" ? (caps.ffmpeg as any)?.version || "available" : caps?.ffmpeg ? "available" : "missing"} ok={Boolean(typeof caps?.ffmpeg === "object" ? (caps.ffmpeg as any)?.available : caps?.ffmpeg)} />
            <CapCard label="Faster-Whisper" value={caps?.speech?.faster_whisper || "—"} ok={Boolean(caps?.speech?.faster_whisper)} />
            <CapCard label="Scene detection" value={caps?.vision?.scene_detection || "—"} ok={true} />
            <CapCard label="Face detection" value={caps?.vision?.face_detection || "—"} ok={true} />
            <CapCard label="OpenCV" value={caps?.vision?.opencv || "—"} ok={Boolean(caps?.vision?.opencv)} />
            <CapCard label="MediaPipe" value={caps?.vision?.mediapipe_installed ? "installed" : "optional, not installed"} ok={Boolean(caps?.vision?.mediapipe_installed)} />
            <CapCard label="Transformers" value={caps?.audio_classifier?.transformers_installed ? "installed" : "optional, not installed"} ok={Boolean(caps?.audio_classifier?.transformers_installed)} />
            <CapCard label="pyannote" value={caps?.diarization?.installed ? "installed" : "optional, not installed"} ok={Boolean(caps?.diarization?.installed)} />
            <CapCard label="yt-dlp" value={caps?.yt_dlp || "—"} ok={Boolean(caps?.yt_dlp)} />
            <CapCard label="Local LLM" value={caps?.llm?.available ? caps.llm.model || "available" : caps?.llm?.error || "not available"} ok={Boolean(caps?.llm?.available)} />
            <CapCard label="GPU (CUDA)" value={caps?.gpu?.gpu_name || (caps?.gpu?.ctranslate2_cuda_devices ? `${caps.gpu.ctranslate2_cuda_devices} device(s)` : "CPU only")} ok={Boolean(caps?.gpu?.torch_cuda || caps?.gpu?.ctranslate2_cuda_devices)} />
            <CapCard label="Disk free" value={caps?.disk?.free_gb ? `${caps.disk.free_gb} GB` : "—"} ok={true} />
          </div>
        </Section>
      </div>

      <div className="mt-6 flex justify-end">
        <button type="button" onClick={save} disabled={saving} className="btn btn-primary">
          {saving ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
          {savedAt && Date.now() - savedAt < 2500 ? "Saved" : "Save changes"}
        </button>
      </div>
    </div>
  );
}

function Toggle({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      onClick={() => onChange(!value)}
      className={classNames(
        "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors",
        value ? "border-violet-400/40 bg-violet-500/60" : "border-white/[0.1] bg-white/[0.06]",
      )}
      aria-pressed={value}
    >
      <span
        className={classNames(
          "inline-block h-4 w-4 transform rounded-full bg-white transition-transform",
          value ? "translate-x-6" : "translate-x-1",
        )}
      />
    </button>
  );
}

function CapCard({ label, value, ok }: { label: string; value: string; ok: boolean }) {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12px] font-medium text-zinc-300">{label}</span>
        <span className={`h-2 w-2 rounded-full ${ok ? "bg-emerald-400" : "bg-zinc-600"}`} />
      </div>
      <p className="mt-1.5 truncate text-[11px] text-zinc-500" title={value}>
        {value}
      </p>
    </div>
  );
}