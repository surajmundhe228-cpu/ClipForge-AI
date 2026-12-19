"""HTTP API routes for ClipForge AI."""
from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from typing import AsyncIterator
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from backend.core.config import (
    APP_NAME, APP_VERSION, DEFAULT_SETTINGS, EXPORT_MODES, QUALITY_PRESETS, SUBTITLE_STYLES, TEMP_DIR, UPLOAD_DIR,
    DEVICE_OPTIONS, WHISPER_MODELS,
)
from backend.core.errors import ClipForgeError, FileTooLargeError
from backend.database import repository as repo
from backend.models.schemas import (
    FeedbackRequest, OpenFolderRequest, RegenerateRequest, SettingsUpdate, URLJobRequest,
)
from backend.services import job_service
from backend.services.capabilities import get_capabilities
from backend.services.settings_service import resolve_job_options, update_settings
from integrations.base import check_upload_filename

router = APIRouter(prefix="/api")

CHUNK_SIZE = 1024 * 1024


def _ascii_filename(name: str, fallback: str = "clip.mp4") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", name or "").strip(" ._")
    return cleaned or fallback


def _stream_file(request: Request, path: Path, *, filename: str, media_type: str, attachment: bool):
    """Stream a local file with HTTP Range support so video seeking works in all browsers."""
    size = path.stat().st_size
    disposition = "attachment" if attachment else "inline"
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": f"{disposition}; filename=\"{_ascii_filename(filename)}\"; filename*=UTF-8''{quote(filename)}",
        "Cache-Control": "no-store",
    }
    range_header = request.headers.get("range") or request.headers.get("Range")
    start, end = 0, size - 1
    status = 200
    if range_header:
        match = re.match(r"bytes=(\d*)-(\d*)$", range_header.strip())
        if not match:
            return JSONResponse({"error": {"code": "BAD_RANGE", "message": "Invalid range request."}}, status_code=416, headers={"Content-Range": f"bytes */{size}"})
        start_s, end_s = match.groups()
        if start_s == "" and end_s == "":
            start, end = 0, size - 1
        elif start_s == "":
            length = int(end_s)
            start = max(0, size - length)
            end = size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
        if start >= size or start > end:
            return JSONResponse({"error": {"code": "BAD_RANGE", "message": "Requested range is outside the file."}}, status_code=416, headers={"Content-Range": f"bytes */{size}"})
        end = min(end, size - 1)
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(max(0, end - start + 1))

    async def iterate() -> AsyncIterator[bytes]:
        with open(path, "rb") as handle:
            handle.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = handle.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(iterate(), status_code=status, media_type=media_type, headers=headers)


@router.get("/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION, "local_only": True}


def _settings_payload() -> dict:
    settings = repo.get_settings()
    return {
        "settings": settings,
        "defaults": DEFAULT_SETTINGS,
        "options": {
            "whisper_models": WHISPER_MODELS + ["large-v3"],
            "quality_presets": QUALITY_PRESETS,
            "devices": DEVICE_OPTIONS,
            "subtitle_styles": SUBTITLE_STYLES,
            "export_modes": [{"id": key, **value} for key, value in EXPORT_MODES.items()],
            "weight_labels": {
                "hook": "Hook strength", "entertainment": "Entertainment value", "emotional": "Emotional intensity",
                "unexpected": "Unexpectedness", "shareable": "Shareability", "context": "Context independence",
                "quality": "Audio and visual quality",
            },
        },
        "capabilities": get_capabilities(settings),
    }


@router.get("/settings")
def get_settings_route():
    return _settings_payload()


@router.put("/settings")
def put_settings_route(body: SettingsUpdate):
    update_settings(body.settings or {})
    return _settings_payload()


@router.post("/jobs/url")
def create_url_job_route(body: URLJobRequest):
    job = job_service.create_url_job(body.url, body.options or {})
    return {"job": job}


@router.post("/jobs/upload")
async def create_upload_job_route(file: UploadFile = File(...), options: str = Form("{}")):
    try:
        parsed_options = json.loads(options or "{}")
        if not isinstance(parsed_options, dict):
            parsed_options = {}
    except (ValueError, TypeError):
        parsed_options = {}
    resolved = resolve_job_options(parsed_options)
    max_bytes = int(float(resolved.get("max_video_gb", 8.0)) * 1024 ** 3)
    original_name = check_upload_filename(file.filename or "video.mp4")
    ext = Path(original_name).suffix.lower()
    job_id = job_service.new_job_id()
    saved_path = UPLOAD_DIR / f"{job_id}{ext}"
    size = 0
    try:
        with open(saved_path, "wb") as target:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise FileTooLargeError(
                        f"This file is larger than the {resolved.get('max_video_gb', 8.0)} GB upload limit.",
                        hint="Raise the video size limit in Settings, or upload a shorter/compressed file.",
                    )
                target.write(chunk)
        if size == 0:
            raise ClipForgeError("The uploaded file is empty.", title="Empty file", hint="Choose a video file that contains video data.")
        # Uploaded files live in storage/uploads; keep the metadata path pointing there.
        job = job_service.create_upload_job(job_id, saved_path, original_name, size, parsed_options)
        return {"job": job}
    except Exception:
        try:
            saved_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    finally:
        await file.close()


@router.get("/jobs")
def list_jobs_route(limit: int = 100):
    jobs = repo.list_jobs(limit=max(1, min(300, limit)))
    return {"jobs": jobs}


@router.get("/jobs/{job_id}")
def get_job_route(job_id: str):
    return {"job": job_service.get_job_or_404(job_id)}


@router.delete("/jobs/{job_id}")
def delete_job_route(job_id: str):
    job_service.delete_job(job_id)
    return {"ok": True}


@router.post("/jobs/{job_id}/regenerate")
def regenerate_job_route(job_id: str, body: RegenerateRequest):
    job = job_service.regenerate_job(job_id, body.options or {}, exclude_previous=body.exclude_previous)
    return {"job": job}


@router.post("/jobs/{job_id}/cancel")
def cancel_job_route(job_id: str):
    return {"job": job_service.cancel_job(job_id)}


@router.get("/jobs/{job_id}/clips/{clip_id}/stream")
def stream_clip_route(job_id: str, clip_id: str, request: Request):
    clip = repo.get_clip(clip_id)
    if not clip or clip["job_id"] != job_id:
        raise job_service.ClipFileMissing("This clip does not exist.", hint="Return to the results page and try again.")
    path = job_service.clip_file_path(clip)
    return _stream_file(request, path, filename=path.name, media_type="video/mp4", attachment=False)


@router.get("/jobs/{job_id}/clips/{clip_id}/download")
def download_clip_route(job_id: str, clip_id: str, request: Request):
    clip = repo.get_clip(clip_id)
    if not clip or clip["job_id"] != job_id:
        raise job_service.ClipFileMissing("This clip does not exist.", hint="Return to the results page and try again.")
    path = job_service.clip_file_path(clip)
    repo.add_feedback_event(clip_id, job_id, "download", clip["category"], clip.get("score_breakdown") or {})
    return _stream_file(request, path, filename=path.name, media_type="video/mp4", attachment=True)


@router.post("/clips/{clip_id}/feedback")
def clip_feedback_route(clip_id: str, body: FeedbackRequest):
    clip = repo.get_clip(clip_id)
    if not clip:
        raise job_service.ClipFileMissing("This clip does not exist.", hint="Return to the results page and try again.")
    action = body.action
    repo.add_feedback_event(clip_id, clip["job_id"], action, clip["category"], clip.get("score_breakdown") or {})
    if action in ("keep", "discard"):
        repo.set_clip_feedback(clip_id, action if action == "keep" else "discard")
    updated = repo.get_clip(clip_id)
    return {"clip": updated, "feedback": repo.get_feedback_profile()}


@router.get("/jobs/{job_id}/download-zip")
def download_zip_route(job_id: str, request: Request):
    zip_path = job_service.build_zip(job_id)
    filename = f"ClipForge_AI_{job_id[:8]}.zip"
    return _stream_file(request, zip_path, filename=filename, media_type="application/zip", attachment=True)


@router.post("/jobs/{job_id}/open-folder")
def open_folder_route(job_id: str, body: OpenFolderRequest | None = None):
    return job_service.open_output_folder(job_id, body.clip_id if body else None)
