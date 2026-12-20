"""Application paths and local configuration."""
from __future__ import annotations

import copy
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
STORAGE_DIR = Path(os.getenv("CLIPFORGE_STORAGE_DIR", ROOT_DIR / "storage")).resolve()
OUTPUT_DIR = Path(os.getenv("CLIPFORGE_OUTPUT_DIR", ROOT_DIR / "output")).resolve()
TEMP_DIR = Path(os.getenv("CLIPFORGE_TEMP_DIR", ROOT_DIR / "temp")).resolve()
MODELS_DIR = Path(os.getenv("CLIPFORGE_MODELS_DIR", ROOT_DIR / "models")).resolve()
DATABASE_PATH = Path(os.getenv("CLIPFORGE_DB", STORAGE_DIR / "clipforge.db")).resolve()

UPLOAD_DIR = STORAGE_DIR / "uploads"
JOBS_DIR = STORAGE_DIR / "jobs"
CACHE_DIR = STORAGE_DIR / "cache"

for _directory in (STORAGE_DIR, OUTPUT_DIR, TEMP_DIR, MODELS_DIR, UPLOAD_DIR, JOBS_DIR, CACHE_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

APP_NAME = "ClipForge AI"
APP_VERSION = "1.0.0"
LOCAL_HOST = "127.0.0.1"
LOCAL_PORT = int(os.getenv("CLIPFORGE_PORT", "8000"))
FRONTEND_URL = os.getenv("CLIPFORGE_FRONTEND_URL", "http://localhost:3000")

ALLOWED_UPLOAD_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg", ".ts"}
ALLOWED_PLATFORMS = ["YouTube", "Twitch", "Kick", "Direct video URLs"]

DEFAULT_WEIGHTS = {
    "hook": 20.0,
    "entertainment": 20.0,
    "emotional": 15.0,
    "unexpected": 15.0,
    "shareable": 15.0,
    "context": 10.0,
    "quality": 5.0,
}

EXPORT_MODES = {
    "vertical_1080": {"label": "1080p vertical (9:16)", "width": 1080, "height": 1920},
    "vertical_720": {"label": "720p vertical (9:16)", "width": 720, "height": 1280},
    "original_aspect": {"label": "Original aspect ratio", "width": None, "height": None},
    "landscape_1080": {"label": "1080p landscape (16:9)", "width": 1920, "height": 1080},
}

SUBTITLE_STYLES = [
    {"id": "bold_creator", "label": "Bold creator"},
    {"id": "classic_white", "label": "Classic white"},
    {"id": "keyword_highlight", "label": "Highlighted keywords"},
    {"id": "minimal_professional", "label": "Minimal professional"},
    {"id": "dynamic_word", "label": "Dynamic word-by-word"},
]

WHISPER_MODELS = ["tiny", "base", "small", "medium"]  # "large-v3" can also be typed by the user
QUALITY_PRESETS = ["fast", "balanced", "quality"]
DEVICE_OPTIONS = ["auto", "cpu", "cuda"]


def _env_choice(name: str, allowed: set[str], fallback: str) -> str:
    value = os.getenv(name, "").strip().lower()
    return value if value in allowed else fallback


# Defaults can be tuned per deployment (for example a smaller model on a
# 512 MB host) without changing the code or exposing any secret.
_DEFAULT_WHISPER_MODEL = _env_choice(
    "CLIPFORGE_DEFAULT_WHISPER_MODEL",
    set(WHISPER_MODELS) | {"large-v3", "large-v2", "distil-large-v3"},
    "base",
)
_DEFAULT_PROCESSING_QUALITY = _env_choice(
    "CLIPFORGE_DEFAULT_PROCESSING_QUALITY", set(QUALITY_PRESETS), "balanced"
)
_DEFAULT_EXPORT_MODE = _env_choice(
    "CLIPFORGE_DEFAULT_EXPORT_MODE", set(EXPORT_MODES), "vertical_1080"
)
_DEFAULT_COMPUTE_DEVICE = _env_choice(
    "CLIPFORGE_DEFAULT_COMPUTE_DEVICE", set(DEVICE_OPTIONS), "auto"
)

DEFAULT_SETTINGS = {
    "whisper_model": _DEFAULT_WHISPER_MODEL,
    "whisper_language": "auto",
    "compute_device": _DEFAULT_COMPUTE_DEVICE,
    "processing_quality": _DEFAULT_PROCESSING_QUALITY,
    "max_clips": 4,
    "min_viral_score": 42.0,
    "min_duration": 12.0,
    "preferred_min_duration": 18.0,
    "preferred_max_duration": 55.0,
    "max_duration": 75.0,
    "subtitle_style": "bold_creator",
    "captions_enabled": True,
    "export_mode": _DEFAULT_EXPORT_MODE,
    "remove_silence": True,
    "silence_min_gap": 0.9,
    "zoom_effect": True,
    "llm_enabled": True,
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "llama3.2:3b",
    "llm_max_candidates": 6,
    "use_feedback": True,
    "max_video_gb": 8.0,
    "keep_temp": False,
    "audio_classifier_enabled": False,
    "audio_classifier_model": "MIT/ast-finetuned-audioset-10-10-0.4593",
    "diarization_enabled": False,
    "weights": copy.deepcopy(DEFAULT_WEIGHTS),
}

# Options a client may send for a single job. They override saved defaults for that job only.
JOB_OPTION_KEYS = {
    "whisper_model",
    "whisper_language",
    "compute_device",
    "processing_quality",
    "max_clips",
    "min_viral_score",
    "min_duration",
    "preferred_min_duration",
    "preferred_max_duration",
    "max_duration",
    "subtitle_style",
    "captions_enabled",
    "export_mode",
    "remove_silence",
    "silence_min_gap",
    "zoom_effect",
    "llm_enabled",
    "use_feedback",
    "keep_temp",
    "weights",
}


def get_default_settings() -> dict:
    return copy.deepcopy(DEFAULT_SETTINGS)
