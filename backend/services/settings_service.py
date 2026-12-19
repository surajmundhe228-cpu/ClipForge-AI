"""Validation and persistence helpers for settings and per-job options."""
from __future__ import annotations

import re

from ai_engine.viral_scoring.weights import WEIGHT_KEYS
from backend.core.config import (
    DEFAULT_SETTINGS, DEVICE_OPTIONS, EXPORT_MODES, JOB_OPTION_KEYS, QUALITY_PRESETS, SUBTITLE_STYLES,
    WHISPER_MODELS, get_default_settings,
)
from backend.database import repository as repo

_SUBTITLE_IDS = {item["id"] for item in SUBTITLE_STYLES}
_LANG_RE = re.compile(r"^[a-z]{2,3}(-[a-z0-9]{2,8})?$", re.IGNORECASE)
_URL_RE = re.compile(r"^https?://[^\s/]+", re.IGNORECASE)


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _as_float(value, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:
        return default
    return max(low, min(high, number))


def _as_int(value, default: int, low: int, high: int) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def validate_settings(partial: dict, *, base: dict | None = None, allowed_keys: set[str] | None = None) -> dict:
    """Validate a partial settings dict. Unknown keys are ignored. Values are clamped to safe ranges."""
    current = {**get_default_settings(), **(base or {})}
    cleaned: dict = {}
    if not isinstance(partial, dict):
        return cleaned
    for key, raw in partial.items():
        if allowed_keys is not None and key not in allowed_keys:
            continue
        if key not in DEFAULT_SETTINGS or raw is None:
            continue
        if key == "whisper_model":
            value = str(raw).strip().lower()
            cleaned[key] = value if value in WHISPER_MODELS or value in ("large-v3", "large-v2", "distil-large-v3") else current["whisper_model"]
        elif key == "whisper_language":
            value = str(raw).strip()
            cleaned[key] = "auto" if value.lower() in ("", "auto", "detect") else (value if _LANG_RE.match(value) else "auto")
        elif key == "compute_device":
            value = str(raw).strip().lower()
            cleaned[key] = value if value in DEVICE_OPTIONS else current["compute_device"]
        elif key == "processing_quality":
            value = str(raw).strip().lower()
            cleaned[key] = value if value in QUALITY_PRESETS else current["processing_quality"]
        elif key == "max_clips":
            cleaned[key] = _as_int(raw, int(current["max_clips"]), 1, 6)
        elif key == "min_viral_score":
            cleaned[key] = round(_as_float(raw, float(current["min_viral_score"]), 0.0, 100.0), 1)
        elif key == "min_duration":
            cleaned[key] = round(_as_float(raw, float(current["min_duration"]), 5.0, 60.0), 1)
        elif key in ("preferred_min_duration", "preferred_max_duration", "max_duration"):
            cleaned[key] = round(_as_float(raw, float(current[key]), 5.0, 180.0), 1)
        elif key == "subtitle_style":
            value = str(raw).strip()
            cleaned[key] = value if value in _SUBTITLE_IDS else current["subtitle_style"]
        elif key == "export_mode":
            value = str(raw).strip()
            cleaned[key] = value if value in EXPORT_MODES else current["export_mode"]
        elif key in ("remove_silence", "zoom_effect", "llm_enabled", "use_feedback", "keep_temp", "audio_classifier_enabled", "diarization_enabled", "captions_enabled"):
            cleaned[key] = _as_bool(raw)
        elif key == "silence_min_gap":
            cleaned[key] = round(_as_float(raw, float(current["silence_min_gap"]), 0.6, 3.0), 2)
        elif key == "llm_max_candidates":
            cleaned[key] = _as_int(raw, int(current["llm_max_candidates"]), 0, 12)
        elif key == "max_video_gb":
            cleaned[key] = round(_as_float(raw, float(current["max_video_gb"]), 0.1, 50.0), 2)
        elif key == "ollama_url":
            value = str(raw).strip().rstrip("/")
            cleaned[key] = value if _URL_RE.match(value) else current["ollama_url"]
        elif key == "ollama_model":
            value = str(raw).strip()
            cleaned[key] = value[:80] if value else current["ollama_model"]
        elif key == "audio_classifier_model":
            value = str(raw).strip()
            cleaned[key] = value[:160] if value else current["audio_classifier_model"]
        elif key == "weights":
            if not isinstance(raw, dict):
                continue
            weights = {k: float(v) for k, v in (current.get("weights") or DEFAULT_SETTINGS["weights"]).items() if k in WEIGHT_KEYS}
            for weight_key in WEIGHT_KEYS:
                if weight_key in raw:
                    weights[weight_key] = round(_as_float(raw[weight_key], float(weights.get(weight_key, 0.0)), 0.0, 100.0), 1)
            if sum(weights.values()) <= 0:
                weights = {k: float(DEFAULT_SETTINGS["weights"][k]) for k in WEIGHT_KEYS}
            cleaned[key] = weights

    # Cross-field duration constraints.
    min_d = float(cleaned.get("min_duration", current["min_duration"]))
    pref_min = float(cleaned.get("preferred_min_duration", current["preferred_min_duration"]))
    pref_max = float(cleaned.get("preferred_max_duration", current["preferred_max_duration"]))
    max_d = float(cleaned.get("max_duration", current["max_duration"]))
    pref_min = max(min_d, pref_min)
    pref_max = max(pref_min, pref_max)
    max_d = max(pref_max, max_d)
    if "preferred_min_duration" in cleaned or "min_duration" in cleaned:
        cleaned["preferred_min_duration"] = pref_min
    if "preferred_max_duration" in cleaned or "preferred_min_duration" in cleaned or "min_duration" in cleaned:
        cleaned["preferred_max_duration"] = pref_max
    if "max_duration" in cleaned or "preferred_max_duration" in cleaned or "preferred_min_duration" in cleaned:
        cleaned["max_duration"] = max_d
    return cleaned


def update_settings(partial: dict) -> dict:
    cleaned = validate_settings(partial, allowed_keys=set(DEFAULT_SETTINGS.keys()))
    if cleaned:
        repo.save_settings(cleaned)
    return repo.get_settings()


def resolve_job_options(partial: dict | None, *, base_job_options: dict | None = None) -> dict:
    """Merge saved settings + base job options + request options, validate, return full job settings."""
    saved = repo.get_settings()
    base = {**saved, **(base_job_options or {})}
    subset = {k: v for k, v in (partial or {}).items() if k in JOB_OPTION_KEYS}
    cleaned = validate_settings(subset, base=base, allowed_keys=JOB_OPTION_KEYS)
    return {**base, **cleaned}
