import type { CreateJobResponse, FeedbackProfile, Job, JobOptions, SettingsPayload } from "./types";

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  code: string;
  title: string;
  hint?: string | null;
  details?: string | null;
  status: number;

  constructor(message: string, opts: Partial<ApiError> = {}) {
    super(message);
    this.name = "ApiError";
    this.code = opts.code || "REQUEST_FAILED";
    this.title = opts.title || "Something went wrong";
    this.hint = opts.hint;
    this.details = opts.details;
    this.status = opts.status || 0;
  }
}

export function friendlyFetchError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  if (error instanceof DOMException && error.name === "AbortError") {
    return new ApiError("The request was cancelled.", { title: "Cancelled" });
  }
  return new ApiError(
    "Could not reach the ClipForge AI backend. The server may be waking up after a period of inactivity.",
    {
      code: "BACKEND_UNREACHABLE",
      title: "Backend is not reachable",
      hint: "Wait about a minute and try again. Locally, run START_CLIPFORGE.bat again, or start the backend with: .venv\\Scripts\\python -m uvicorn backend.main:app --port 8000",
    },
  );
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers || {}),
      },
      cache: "no-store",
    });
  } catch (error) {
    throw friendlyFetchError(error);
  }
  if (!response.ok) {
    let payload: { error?: { code?: string; title?: string; message?: string; hint?: string; details?: string }; detail?: unknown } | null = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const info = payload?.error;
    const detailMessage =
      typeof payload?.detail === "string"
        ? payload.detail
        : Array.isArray(payload?.detail)
          ? "Some request fields are not valid. Check the values and try again."
          : undefined;
    throw new ApiError(info?.message || detailMessage || `Request failed with status ${response.status}.`, {
      code: info?.code || "REQUEST_FAILED",
      title: info?.title || (response.status === 404 ? "Not found" : "Request failed"),
      hint: info?.hint,
      details: info?.details,
      status: response.status,
    });
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<{ status: string; app: string; version: string }>("/api/health"),

  getSettings: () => request<SettingsPayload>("/api/settings"),

  saveSettings: (settings: Record<string, unknown>) =>
    request<SettingsPayload>("/api/settings", {
      method: "PUT",
      body: JSON.stringify({ settings }),
    }),

  createUrlJob: (url: string, options: JobOptions) =>
    request<CreateJobResponse>("/api/jobs/url", {
      method: "POST",
      body: JSON.stringify({ url, options }),
    }),

  listJobs: (limit = 100) => request<{ jobs: Job[] }>(`/api/jobs?limit=${limit}`),

  getJob: (jobId: string) => request<{ job: Job }>(`/api/jobs/${encodeURIComponent(jobId)}`),

  deleteJob: (jobId: string) =>
    request<{ ok: boolean }>(`/api/jobs/${encodeURIComponent(jobId)}`, { method: "DELETE" }),

  regenerateJob: (jobId: string, options: JobOptions = {}, excludePrevious = true) =>
    request<{ job: Job }>(`/api/jobs/${encodeURIComponent(jobId)}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ options, exclude_previous: excludePrevious }),
    }),

  feedback: (clipId: string, action: "keep" | "discard" | "download" | "open") =>
    request<{ clip: Job["clips"][number]; feedback: FeedbackProfile }>(
      `/api/clips/${encodeURIComponent(clipId)}/feedback`,
      { method: "POST", body: JSON.stringify({ action }) },
    ),

  openFolder: (jobId: string, clipId?: string) =>
    request<{ opened: boolean; path: string }>(`/api/jobs/${encodeURIComponent(jobId)}/open-folder`, {
      method: "POST",
      body: JSON.stringify({ clip_id: clipId || null }),
    }),
};

/** Upload with real progress events (fetch does not report upload progress). */
export function uploadVideo(
  file: File,
  options: JobOptions,
  onProgress: (percent: number) => void,
): Promise<CreateJobResponse> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file, file.name);
    form.append("options", JSON.stringify(options));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/api/jobs/upload`);
    xhr.timeout = 0;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = () => {
      let payload: { job?: Job; error?: { code?: string; title?: string; message?: string; hint?: string; details?: string }; detail?: unknown } | null = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        payload = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && payload?.job) {
        onProgress(100);
        resolve({ job: payload.job });
        return;
      }
      const info = payload?.error;
      reject(
        new ApiError(info?.message || `Upload failed with status ${xhr.status}.`, {
          code: info?.code || "UPLOAD_FAILED",
          title: info?.title || "Upload failed",
          hint: info?.hint,
          details: info?.details,
          status: xhr.status,
        }),
      );
    };
    xhr.onerror = () => reject(friendlyFetchError(new Error("network")));
    xhr.ontimeout = () => reject(new ApiError("The upload timed out.", { title: "Upload timed out" }));
    xhr.send(form);
  });
}

export function clipStreamUrl(jobId: string, clipId: string): string {
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/stream`;
}

export function clipDownloadUrl(jobId: string, clipId: string): string {
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/download`;
}

export function zipDownloadUrl(jobId: string): string {
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/download-zip`;
}
