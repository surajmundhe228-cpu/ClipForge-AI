"""Processing stage definitions shared by the API, worker and UI."""
from __future__ import annotations

STAGES = [
    {"key": "loading", "label": "Loading video", "weight": 8},
    {"key": "extracting_audio", "label": "Extracting audio", "weight": 5},
    {"key": "transcribing", "label": "Transcribing", "weight": 25},
    {"key": "analyzing_content", "label": "Analyzing content", "weight": 15},
    {"key": "finding_moments", "label": "Finding interesting moments", "weight": 12},
    {"key": "ranking_clips", "label": "Ranking clips", "weight": 7},
    {"key": "editing_videos", "label": "Editing videos", "weight": 10},
    {"key": "adding_captions", "label": "Adding captions", "weight": 6},
    {"key": "rendering", "label": "Rendering HD output", "weight": 12},
]

STAGE_KEYS = [stage["key"] for stage in STAGES]
STAGE_MAP = {stage["key"]: stage for stage in STAGES}


def make_stages() -> list[dict]:
    return [
        {
            "key": stage["key"],
            "label": stage["label"],
            "weight": stage["weight"],
            "status": "pending",
            "progress": 0.0,
            "message": "",
        }
        for stage in STAGES
    ]


def overall_progress(stages: list[dict]) -> float:
    total_weight = sum(float(s.get("weight", 0)) for s in stages) or 1.0
    earned = 0.0
    for stage in stages:
        status = stage.get("status", "pending")
        weight = float(stage.get("weight", 0))
        if status in ("done", "skipped"):
            earned += weight
        elif status == "active":
            earned += weight * max(0.0, min(1.0, float(stage.get("progress", 0))))
        elif status == "error":
            earned += weight * max(0.0, min(1.0, float(stage.get("progress", 0))))
    return round(min(100.0, max(0.0, earned / total_weight * 100.0)), 1)
