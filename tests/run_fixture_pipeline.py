"""Dev helper: run the pipeline directly on the synthetic fixture and print results."""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.core.config import UPLOAD_DIR
from backend.database import repository as repo
from backend.services.job_service import create_upload_job, new_job_id
from backend.workers.queue import job_queue

FIXTURE = ROOT / "tests" / "fixtures" / "demo_clip_source.mp4"


def main() -> None:
    repo.init_repository()
    model = sys.argv[1] if len(sys.argv) > 1 else "tiny"
    quality = sys.argv[2] if len(sys.argv) > 2 else "fast"
    job_id = new_job_id()
    saved = UPLOAD_DIR / f"{job_id}.mp4"
    shutil.copyfile(FIXTURE, saved)
    options = {
        "whisper_model": model, "processing_quality": quality, "compute_device": "auto",
        "max_clips": 4, "min_viral_score": 42, "subtitle_style": "bold_creator",
        "export_mode": "vertical_1080", "llm_enabled": False, "remove_silence": True, "zoom_effect": True,
    }
    create_upload_job(job_id, saved, FIXTURE.name, saved.stat().st_size, options)
    print("job", job_id)
    started = time.time()
    last_stage = None
    while time.time() - started < 900:
        job = repo.get_job(job_id)
        if job["current_stage"] != last_stage or job["status"] in ("completed", "failed"):
            print(f"[{time.time() - started:6.1f}s] {job['status']} | {job['current_stage']} {job['progress']}% | {job['message']}")
            last_stage = job["current_stage"]
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    job = repo.get_job(job_id)
    print("STATUS:", job["status"], "| elapsed", round(time.time() - started, 1))
    if job.get("error"):
        print("ERROR:", json.dumps(job["error"], indent=2)[:2000])
    print("SUMMARY:", json.dumps(job.get("summary") or {}, indent=2, ensure_ascii=False)[:5000])
    for clip in job.get("clips") or []:
        print("CLIP:", clip["idx"], "|", clip["title"], "|", clip["score"], "|", clip["category"], "|", clip["start_time"], "-", clip["end_time"], "|", clip["width"], "x", clip["height"], "|", clip["duration"], "s |", clip["file_path"])
        print("  DESC:", clip["description"][:200])
        print("  TAGS:", clip["hashtags"])
        print("  SCORES:", clip["score_breakdown"].get("scores"))
    print("JOB_ID_FOR_DEBUG:", job_id)
    job_queue.shutdown()


if __name__ == "__main__":
    main()
