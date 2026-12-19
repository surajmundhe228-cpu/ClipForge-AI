"""Data access functions for jobs, clips, settings and feedback."""
from __future__ import annotations

import copy
import json
import sqlite3
from typing import Any

from backend.core.config import DEFAULT_SETTINGS, get_default_settings
from backend.core.stages import STAGE_MAP, make_stages, overall_progress
from backend.database.db import db_session, init_db, utc_now

JSON_JOB_FIELDS = {"options_json", "metadata_json", "stages_json", "summary_json", "avoid_ranges_json"}
JSON_CLIP_FIELDS = {"hashtags_json", "score_breakdown_json"}
JOB_FIELDS = {
    "source_type", "source_value", "source_title", "original_filename", "status", "current_stage",
    "current_stage_label", "stage_progress", "progress", "message", "error_code", "error_title",
    "error_message", "error_hint", "error_details", "options_json", "metadata_json", "stages_json",
    "content_type", "content_type_label", "content_type_confidence", "summary_json",
    "avoid_ranges_json", "revision", "updated_at", "started_at", "completed_at",
}
CLIP_FIELDS = {
    "idx", "title", "description", "hashtags_json", "caption", "category", "category_label", "reason",
    "transcript", "start_time", "end_time", "duration", "score", "score_breakdown_json", "file_path",
    "file_size", "width", "height", "subtitle_style", "export_mode", "export_label", "source_mode",
    "feedback", "created_at",
}


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _loads(value: Any, fallback: Any) -> Any:
    if value is None or value == "":
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def init_repository() -> None:
    init_db()
    for key, value in DEFAULT_SETTINGS.items():
        with db_session() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value_json, updated_at) VALUES (?, ?, ?)",
                (key, _dumps(value), utc_now()),
            )


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def get_settings() -> dict:
    init_repository()
    settings = get_default_settings()
    with db_session() as conn:
        rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
    for row in rows:
        settings[row["key"]] = _loads(row["value_json"], settings.get(row["key"]))
    return settings


def save_settings(partial: dict) -> dict:
    init_repository()
    if "weights" in partial and isinstance(partial["weights"], dict):
        merged_weights = dict(partial["weights"])
        partial = {**partial, "weights": merged_weights}
    now = utc_now()
    with db_session() as conn:
        for key, value in partial.items():
            conn.execute(
                "INSERT INTO settings(key, value_json, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                (key, _dumps(value), now),
            )
    return get_settings()


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def _normalize_job_row(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    job = dict(row)
    job["options"] = _loads(job.pop("options_json", None), {})
    job["metadata"] = _loads(job.pop("metadata_json", None), {})
    job["stages"] = _loads(job.pop("stages_json", None), make_stages())
    job["summary"] = _loads(job.pop("summary_json", None), {})
    job["avoid_ranges"] = _loads(job.pop("avoid_ranges_json", None), [])
    job["error"] = None
    if job.get("error_code") or job.get("error_message"):
        job["error"] = {
            "code": job.pop("error_code", None) or "INTERNAL_ERROR",
            "title": job.pop("error_title", None) or "Processing failed",
            "message": job.pop("error_message", None) or "Processing failed.",
            "hint": job.pop("error_hint", None),
            "details": job.pop("error_details", None),
        }
    else:
        for key in ("error_code", "error_title", "error_message", "error_hint", "error_details"):
            job.pop(key, None)
    return job


def _normalize_clip_row(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    clip = dict(row)
    clip["hashtags"] = _loads(clip.pop("hashtags_json", None), [])
    clip["score_breakdown"] = _loads(clip.pop("score_breakdown_json", None), {})
    return clip


def create_job(
    job_id: str,
    *,
    source_type: str,
    source_value: str,
    original_filename: str = "",
    source_title: str = "",
    options: dict | None = None,
    revision: int = 0,
    avoid_ranges: list | None = None,
) -> dict:
    now = utc_now()
    stages = make_stages()
    stages[0]["status"] = "active"
    stages[0]["message"] = "Waiting in queue"
    with db_session() as conn:
        conn.execute(
            """INSERT INTO jobs(
                id, source_type, source_value, source_title, original_filename, status,
                current_stage, current_stage_label, stage_progress, progress, message,
                options_json, metadata_json, stages_json, summary_json, avoid_ranges_json,
                revision, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'queued', 'loading', 'Loading video', 0, 0, ?, ?, '{}', ?, '{}', ?, ?, ?, ?)""",
            (
                job_id, source_type, source_value, source_title, original_filename, "Waiting in queue",
                _dumps(options or {}), _dumps(stages), _dumps(avoid_ranges or []), int(revision), now, now,
            ),
        )
    return get_job(job_id)  # type: ignore[return-value]


def update_job(job_id: str, fields: dict[str, Any]) -> None:
    updates: dict[str, Any] = {}
    for key, value in fields.items():
        if key not in JOB_FIELDS:
            raise ValueError(f"Unknown job field: {key}")
        if key in JSON_JOB_FIELDS and not isinstance(value, str):
            value = _dumps(value)
        updates[key] = value
    updates["updated_at"] = utc_now()
    assignments = ", ".join(f"{key}=?" for key in updates)
    with db_session() as conn:
        conn.execute(
            f"UPDATE jobs SET {assignments} WHERE id=?",
            (*updates.values(), job_id),
        )


def update_job_stage(job_id: str, stage_key: str, progress: float, message: str = "", status: str | None = None) -> dict:
    """Update one stage, mark earlier stages done and later ones pending. Returns computed fields."""
    job = get_job(job_id, include_clips=False)
    if not job:
        raise KeyError(job_id)
    stages = job["stages"]
    order = list(STAGE_MAP.keys())
    current_idx = order.index(stage_key)
    progress = max(0.0, min(1.0, float(progress)))
    for index, stage in enumerate(stages):
        if index < current_idx:
            if stage["status"] not in ("skipped", "error"):
                stage["status"] = "done"
                stage["progress"] = 1.0
        elif index == current_idx:
            stage["status"] = status or ("done" if progress >= 1.0 else "active")
            stage["progress"] = 1.0 if stage["status"] in ("done", "skipped") else progress
            stage["message"] = message
        else:
            stage["status"] = "pending"
            stage["progress"] = 0.0
    overall = overall_progress(stages)
    fields = {
        "stages_json": stages,
        "current_stage": stage_key,
        "current_stage_label": STAGE_MAP[stage_key]["label"],
        "stage_progress": progress,
        "progress": overall,
        "message": message,
        "status": "processing",
    }
    if job.get("started_at") is None:
        fields["started_at"] = utc_now()
    update_job(job_id, fields)
    return {"progress": overall, "stages": stages, "message": message}


def mark_job_skipped(job_id: str, stage_key: str, message: str = "") -> None:
    job = get_job(job_id, include_clips=False)
    if not job:
        return
    stages = job["stages"]
    for stage in stages:
        if stage["key"] == stage_key:
            stage["status"] = "skipped"
            stage["progress"] = 1.0
            stage["message"] = message
            break
    update_job(job_id, {"stages_json": stages, "progress": overall_progress(stages), "message": message})


def mark_job_completed(job_id: str, summary: dict | None = None) -> None:
    job = get_job(job_id, include_clips=False)
    if not job:
        return
    stages = job["stages"]
    for stage in stages:
        if stage["status"] not in ("skipped",):
            stage["status"] = "done"
            stage["progress"] = 1.0
    now = utc_now()
    update_job(job_id, {
        "status": "completed",
        "stages_json": stages,
        "progress": 100.0,
        "stage_progress": 1.0,
        "message": "Clips are ready",
        "summary_json": summary or {},
        "completed_at": now,
    })


def mark_job_failed(job_id: str, error: dict) -> None:
    job = get_job(job_id, include_clips=False)
    if not job:
        return
    stages = job["stages"]
    current = job.get("current_stage")
    for stage in stages:
        if stage["key"] == current and stage["status"] not in ("done", "skipped"):
            stage["status"] = "error"
        elif stage["key"] == current and stage["status"] == "done":
            # A later failure without stage update: leave done stages, flag final active if any.
            pass
    update_job(job_id, {
        "status": "failed",
        "stages_json": stages,
        "error_code": error.get("code", "INTERNAL_ERROR"),
        "error_title": error.get("title", "Processing failed"),
        "error_message": error.get("message", "Processing failed."),
        "error_hint": error.get("hint"),
        "error_details": error.get("details"),
        "message": error.get("message", "Processing failed."),
    })


def mark_job_cancelled(job_id: str) -> None:
    job = get_job(job_id, include_clips=False)
    if not job:
        return
    stages = job["stages"]
    current = job.get("current_stage")
    for stage in stages:
        if stage["key"] == current and stage["status"] not in ("done", "skipped"):
            stage["status"] = "error"
    update_job(job_id, {
        "status": "cancelled",
        "stages_json": stages,
        "message": "Processing was cancelled.",
    })


def get_job(job_id: str, include_clips: bool = True) -> dict | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        job = _normalize_job_row(row)
        if job and include_clips:
            clip_rows = conn.execute("SELECT * FROM clips WHERE job_id=? ORDER BY idx", (job_id,)).fetchall()
            job["clips"] = [_normalize_clip_row(r) for r in clip_rows]
    return job


def list_jobs(limit: int = 100) -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        jobs = []
        for row in rows:
            job = _normalize_job_row(row)
            if not job:
                continue
            clip_rows = conn.execute("SELECT * FROM clips WHERE job_id=? ORDER BY idx", (job["id"],)).fetchall()
            job["clips"] = [_normalize_clip_row(r) for r in clip_rows]
            jobs.append(job)
    return jobs


def delete_job(job_id: str) -> bool:
    with db_session() as conn:
        cursor = conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        return cursor.rowcount > 0


def reset_job_for_regenerate(job_id: str, options: dict, avoid_ranges: list[tuple[float, float]]) -> dict | None:
    stages = make_stages()
    stages[0]["status"] = "active"
    stages[0]["message"] = "Waiting in queue"
    now = utc_now()
    with db_session() as conn:
        conn.execute("DELETE FROM clips WHERE job_id=?", (job_id,))
        conn.execute(
            """UPDATE jobs SET status='queued', current_stage='loading', current_stage_label='Loading video',
                stage_progress=0, progress=0, message='Waiting in queue', error_code=NULL, error_title=NULL,
                error_message=NULL, error_hint=NULL, error_details=NULL, options_json=?, stages_json=?,
                summary_json='{}', avoid_ranges_json=?, revision=revision+1, updated_at=?, started_at=NULL,
                completed_at=NULL, content_type=NULL, content_type_label=NULL, content_type_confidence=NULL
                WHERE id=?""",
            (_dumps(options), _dumps(stages), _dumps([list(r) for r in avoid_ranges]), now, job_id),
        )
    return get_job(job_id)


def recover_interrupted_jobs() -> None:
    """Jobs left in 'processing' by a previous backend run are marked failed, never left spinning."""
    with db_session() as conn:
        rows = conn.execute("SELECT id, progress, current_stage_label FROM jobs WHERE status='processing'").fetchall()
        for row in rows:
            stages = make_stages()
            active_index = 0
            for index, stage in enumerate(stages):
                if index * 10 < row["progress"]:
                    active_index = min(index + 1, len(stages) - 1)
            for index, stage in enumerate(stages):
                if index < active_index:
                    stage["status"] = "done"
                    stage["progress"] = 1.0
                elif index == active_index:
                    stage["status"] = "error"
            now = utc_now()
            conn.execute(
                """UPDATE jobs SET status='failed', error_code='INTERRUPTED', error_title='Processing was interrupted',
                    error_message='The backend stopped while this job was running.',
                    error_hint='Click Regenerate clips to run this job again.', message='Processing was interrupted.',
                    stages_json=?, updated_at=? WHERE id=?""",
                (_dumps(stages), now, row["id"]),
            )


# ---------------------------------------------------------------------------
# Clips
# ---------------------------------------------------------------------------

def add_clip(clip: dict) -> dict:
    data = {key: value for key, value in clip.items() if key in CLIP_FIELDS}
    data.setdefault("created_at", utc_now())
    for key in list(data):
        if key in JSON_CLIP_FIELDS and not isinstance(data[key], str):
            data[key] = _dumps(data[key])
    columns = ", ".join(data.keys())
    placeholders = ", ".join("?" for _ in data)
    with db_session() as conn:
        conn.execute(
            f"INSERT INTO clips(job_id, id, {columns}) VALUES (?, ?, {placeholders})",
            (clip["job_id"], clip["id"], *data.values()),
        )
    return get_clip(clip["id"])  # type: ignore[return-value]


def update_clip(clip_id: str, fields: dict[str, Any]) -> None:
    updates: dict[str, Any] = {}
    for key, value in fields.items():
        if key not in CLIP_FIELDS:
            raise ValueError(f"Unknown clip field: {key}")
        if key in JSON_CLIP_FIELDS and not isinstance(value, str):
            value = _dumps(value)
        updates[key] = value
    if not updates:
        return
    assignments = ", ".join(f"{key}=?" for key in updates)
    with db_session() as conn:
        conn.execute(f"UPDATE clips SET {assignments} WHERE id=?", (*updates.values(), clip_id))


def get_clip(clip_id: str) -> dict | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()
    return _normalize_clip_row(row)


def get_clips_for_job(job_id: str) -> list[dict]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM clips WHERE job_id=? ORDER BY idx", (job_id,)).fetchall()
    return [_normalize_clip_row(row) for row in rows]  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------

def add_feedback_event(clip_id: str, job_id: str, action: str, category: str, breakdown: dict) -> None:
    with db_session() as conn:
        conn.execute(
            "INSERT INTO feedback_events(clip_id, job_id, action, category, score_breakdown_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (clip_id, job_id, action, category, _dumps(breakdown), utc_now()),
        )


def set_clip_feedback(clip_id: str, feedback: str | None) -> None:
    update_clip(clip_id, {"feedback": feedback})


def get_feedback_profile() -> dict:
    """Summarize keep/discard/download feedback per category for a small score adjustment."""
    with db_session() as conn:
        vote_rows = conn.execute(
            "SELECT category, feedback, COUNT(*) AS n FROM clips WHERE feedback IN ('keep','discard') GROUP BY category, feedback"
        ).fetchall()
        download_rows = conn.execute(
            """SELECT c.category AS category, COUNT(DISTINCT f.clip_id) AS n
               FROM feedback_events f JOIN clips c ON c.id = f.clip_id
               WHERE f.action='download' GROUP BY c.category"""
        ).fetchall()
        total_row = conn.execute("SELECT COUNT(*) AS n FROM feedback_events WHERE action IN ('keep','discard')").fetchone()
    stats: dict[str, dict] = {}
    for row in vote_rows:
        entry = stats.setdefault(row["category"], {"keep": 0, "discard": 0, "downloads": 0})
        entry[row["feedback"]] = row["n"]
    for row in download_rows:
        entry = stats.setdefault(row["category"], {"keep": 0, "discard": 0, "downloads": 0})
        entry["downloads"] = row["n"]
    total_votes = int(total_row["n"] or 0) if total_row else 0
    for entry in stats.values():
        votes = entry["keep"] + entry["discard"]
        if votes == 0:
            entry["bias"] = 0.0
        else:
            rate = (entry["keep"] + 0.25 * entry["downloads"]) / (votes + 0.25 * entry["downloads"])
            confidence = min(1.0, votes / 6.0)
            # Small, bounded adjustment: max ±4 points. Never dominates the ranking.
            entry["bias"] = round((rate - 0.5) * 8.0 * confidence, 2)
    return {"total_votes": total_votes, "categories": stats}


def save_uploaded_source_meta(job_id: str, filename: str, size: int) -> None:
    job = get_job(job_id, include_clips=False)
    if not job:
        return
    metadata = job.get("metadata") or {}
    metadata.update({"original_filename": filename, "upload_size": size})
    update_job(job_id, {"metadata_json": metadata})
