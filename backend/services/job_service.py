"""Job creation, regeneration, ZIP creation and local file helpers."""
from __future__ import annotations

import os
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path

from backend.core.config import JOBS_DIR, OUTPUT_DIR, STORAGE_DIR, TEMP_DIR, UPLOAD_DIR
from backend.core.errors import ClipForgeError, InvalidURLError
from backend.database import repository as repo
from backend.services.settings_service import resolve_job_options
from backend.workers.queue import job_queue
from integrations.registry import detect_adapter, platform_name_for


class JobNotFound(ClipForgeError):
    code = "JOB_NOT_FOUND"
    title = "Job not found"


class JobConflict(ClipForgeError):
    code = "JOB_BUSY"
    title = "Job is busy"


class ClipFileMissing(ClipForgeError):
    code = "CLIP_FILE_MISSING"
    title = "Clip file is missing"


def new_job_id() -> str:
    return uuid.uuid4().hex[:12]


def create_upload_job(job_id: str, saved_path: Path, original_filename: str, size: int, options: dict) -> dict:
    resolved = resolve_job_options(options)
    title = Path(original_filename).stem or "Uploaded video"
    job = repo.create_job(
        job_id, source_type="upload", source_value=original_filename, original_filename=original_filename,
        source_title=title, options=resolved,
    )
    metadata = {"source_path": str(saved_path), "original_filename": original_filename, "upload_size": size}
    repo.update_job(job_id, {"metadata_json": metadata})
    job_queue.submit(job_id)
    return repo.get_job(job_id)  # type: ignore[return-value]


def create_url_job(url: str, options: dict) -> dict:
    adapter = detect_adapter(url)  # validates scheme/public host and picks platform adapter
    resolved = resolve_job_options(options)
    job_id = new_job_id()
    job = repo.create_job(
        job_id, source_type="url", source_value=url.strip(), source_title="", options=resolved,
    )
    metadata = {"source_url": url.strip(), "platform": adapter.label, "source_info": {}}
    repo.update_job(job_id, {"metadata_json": metadata})
    job_queue.submit(job_id)
    return repo.get_job(job_id)  # type: ignore[return-value]


def get_job_or_404(job_id: str) -> dict:
    job = repo.get_job(job_id)
    if not job:
        raise JobNotFound("This processing job does not exist. It may have been deleted.", hint="Start a new job from the dashboard.")
    return job


def regenerate_job(job_id: str, options: dict | None, *, exclude_previous: bool = True) -> dict:
    job = get_job_or_404(job_id)
    if job["status"] in ("queued", "processing"):
        raise JobConflict("This job is still running. Wait until it finishes before regenerating clips.")
    resolved = resolve_job_options(options or {}, base_job_options=job.get("options") or {})
    avoid: list[tuple[float, float]] = []
    for item in job.get("avoid_ranges") or []:
        try:
            avoid.append((float(item[0]), float(item[1])))
        except (TypeError, ValueError, IndexError):
            continue
    if exclude_previous and job.get("clips"):
        for clip in job["clips"]:
            avoid.append((float(clip["start_time"]), float(clip["end_time"])))
    # Keep the avoid list bounded so a long regenerate chain still has candidates.
    if len(avoid) > 36:
        avoid = avoid[-36:]
    reset = repo.reset_job_for_regenerate(job_id, resolved, avoid)
    if not reset:
        raise JobNotFound("This processing job does not exist.")
    # If the source was an upload, keep its metadata path after reset (metadata_json was not cleared).
    job_queue.submit(job_id, regenerate=True)
    return repo.get_job(job_id)  # type: ignore[return-value]


def cancel_job(job_id: str) -> dict:
    job = get_job_or_404(job_id)
    if job["status"] not in ("queued", "processing"):
        raise JobConflict("This job is not running, so it cannot be cancelled.")
    repo.update_job(job_id, {"status": "cancelled", "message": "Cancellation requested"})
    return repo.get_job(job_id)  # type: ignore[return-value]


def delete_job(job_id: str) -> None:
    job = get_job_or_404(job_id)
    if job["status"] in ("queued", "processing"):
        raise JobConflict("This job is still running. Wait until it finishes before deleting it.")
    repo.delete_job(job_id)
    for directory in (OUTPUT_DIR / job_id, JOBS_DIR / job_id, TEMP_DIR / "jobs" / job_id):
        shutil.rmtree(directory, ignore_errors=True)
    for upload in UPLOAD_DIR.glob(f"{job_id}.*"):
        try:
            upload.unlink()
        except OSError:
            pass
    zip_path = TEMP_DIR / "zips" / f"{job_id}.zip"
    try:
        zip_path.unlink(missing_ok=True)
    except OSError:
        pass


def clip_file_path(clip: dict) -> Path:
    path = Path(clip.get("file_path") or "")
    if not clip.get("file_path") or not path.exists() or not path.is_file():
        raise ClipFileMissing(
            "The rendered MP4 for this clip is missing from local storage.",
            hint="Click Regenerate clips to render it again.",
        )
    return path


def build_zip(job_id: str) -> Path:
    job = get_job_or_404(job_id)
    clips = [c for c in job.get("clips") or [] if c.get("file_path") and Path(c["file_path"]).exists()]
    if not clips:
        raise ClipFileMissing("There are no rendered clips to put in a ZIP file.", hint="Wait for processing to finish or regenerate the clips.")
    zip_dir = TEMP_DIR / "zips"
    zip_dir.mkdir(parents=True, exist_ok=True)
    zip_path = zip_dir / f"{job_id}.zip"
    tmp_path = zip_dir / f"{job_id}.{uuid.uuid4().hex[:6]}.tmp"
    details_lines = ["ClipForge AI - clip details", ""]
    with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, clip in enumerate(clips, start=1):
            path = Path(clip["file_path"])
            arcname = path.name
            zf.write(path, arcname=arcname)
            details_lines.extend([
                f"{idx}. {clip.get('title', 'Clip')}",
                f"   File: {arcname}",
                f"   Duration: {clip.get('duration', 0):.1f}s | Source timestamps: {clip.get('start_time', 0):.1f}s - {clip.get('end_time', 0):.1f}s",
                f"   Viral potential score: {clip.get('score', 0):.1f}/100 (heuristic, not a guarantee)",
                f"   Category: {clip.get('category_label', clip.get('category', ''))}",
                f"   Reason: {clip.get('reason', '')}",
                f"   Description: {clip.get('description', '')}",
                f"   Caption:\n{clip.get('caption', '')}",
                "",
            ])
        zf.writestr("clip_details.txt", "\n".join(details_lines))
    tmp_path.replace(zip_path)
    return zip_path


def open_output_folder(job_id: str, clip_id: str | None = None) -> dict:
    job = get_job_or_404(job_id)
    folder = OUTPUT_DIR / job_id
    if not folder.exists():
        raise ClipFileMissing("The output folder does not exist yet.", hint="Process the video first.")
    target = str(folder)
    try:
        if os.name == "nt":
            os.startfile(target)  # type: ignore[attr-defined]
        elif sys_platform() == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except Exception as exc:  # noqa: BLE001
        raise ClipForgeError("Could not open the output folder automatically.", hint=f"Open this folder manually: {folder}", details=str(exc)) from exc
    return {"opened": True, "path": target, "clips": len(job.get("clips") or [])}


def sys_platform() -> str:
    import sys

    return sys.platform


def job_source_summary(job: dict) -> dict:
    return {
        "id": job["id"], "source_type": job["source_type"], "source_value": job["source_value"],
        "platform": platform_name_for(job["source_value"]) if job["source_type"] == "url" else "Upload",
    }
