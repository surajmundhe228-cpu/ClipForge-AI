export type JobStatus = "queued" | "processing" | "completed" | "failed";

export interface Stage {
  key: string;
  label: string;
  weight: number;
  status: "pending" | "active" | "done" | "skipped" | "error";
  progress: number;
  message: string;
}

export interface JobError {
  code: string;
  title: string;
  message: string;
  hint?: string | null;
  details?: string | null;
}

export interface ScoreBreakdown {
  scores?: Record<string, number>;
  weights?: Record<string, number>;
  base_score?: number;
  total?: number;
  feedback_adjustment?: number;
  [key: string]: unknown;
}

export interface Clip {
  id: string;
  job_id: string;
  idx: number;
  title: string;
  description: string;
  hashtags: string[];
  caption: string;
  category: string;
  category_label: string;
  reason: string;
  transcript: string;
  start_time: number;
  end_time: number;
  duration: number;
  score: number;
  score_breakdown: ScoreBreakdown;
  file_size: number;
  width: number;
  height: number;
  subtitle_style: string;
  export_mode: string;
  export_label: string;
  source_mode: string;
  feedback: "keep" | "discard" | null;
  created_at: string;
}

export interface MediaInfo {
  duration?: number;
  width?: number;
  height?: number;
  fps?: number;
  has_audio?: boolean;
  size_bytes?: number;
  [key: string]: unknown;
}

export interface JobSummary {
  total_seconds?: number;
  timings?: Record<string, number>;
  warnings?: string[];
  notes?: string[];
  content_type?: { type?: string; label?: string; confidence?: number; reasons?: string[] };
  transcription?: Record<string, unknown>;
  audio?: Record<string, unknown>;
  visual?: Record<string, unknown>;
  llm?: Record<string, unknown>;
  moment_engine?: Record<string, unknown>;
  media?: MediaInfo;
  output_dir?: string;
  [key: string]: unknown;
}

export interface Job {
  id: string;
  source_type: "url" | "upload";
  source_value: string;
  source_title: string;
  original_filename: string;
  status: JobStatus;
  current_stage: string;
  current_stage_label: string;
  stage_progress: number;
  progress: number;
  message: string;
  error: JobError | null;
  options: Record<string, unknown>;
  metadata: Record<string, unknown> & { media?: MediaInfo; source_url?: string; platform?: string };
  stages: Stage[];
  summary: JobSummary;
  avoid_ranges: [number, number][];
  content_type?: string | null;
  content_type_label?: string | null;
  content_type_confidence?: number | null;
  revision: number;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  clips: Clip[];
}

export interface OptionItem {
  id: string;
  label: string;
  width?: number | null;
  height?: number | null;
}

export interface SettingsPayload {
  settings: Record<string, unknown> & {
    weights: Record<string, number>;
  };
  defaults: Record<string, unknown> & { weights: Record<string, number> };
  options: {
    whisper_models: string[];
    quality_presets: string[];
    devices: string[];
    subtitle_styles: { id: string; label: string }[];
    export_modes: OptionItem[];
    weight_labels: Record<string, string>;
  };
  capabilities: {
    ffmpeg: { available: boolean; version?: string | null; source?: string } | boolean;
    speech?: { faster_whisper?: string | null; vad?: string; cached_models?: string[] };
    vision?: {
      opencv?: string | null;
      scene_detection?: string;
      face_detection?: string;
      mediapipe_installed?: boolean;
    };
    audio_classifier?: { enabled?: boolean; transformers_installed?: boolean; note?: string };
    diarization?: { enabled?: boolean; installed?: boolean; hf_token_present?: boolean; note?: string };
    llm?: { available?: boolean; model?: string | null; error?: string | null };
    yt_dlp?: string | null;
    gpu?: {
      ctranslate2_cuda_devices?: number;
      torch_cuda?: boolean;
      gpu_name?: string | null;
      note?: string;
    };
    disk?: { free_gb?: number; total_gb?: number };
    python?: string;
    platform?: string;
  };
}

export interface FeedbackProfile {
  total_votes: number;
  categories: Record<string, { keep: number; discard: number; downloads: number; bias: number }>;
}

export interface CreateJobResponse {
  job: Job;
}

export type JobOptions = Record<string, unknown>;
