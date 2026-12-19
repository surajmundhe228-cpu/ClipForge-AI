"""Report which local engines are available. Used by Settings and diagnostics."""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path

from ai_engine.context_analysis.llm import LocalLLM
from backend.core.config import MODELS_DIR, TEMP_DIR
from backend.database import repository as repo
from video_engine.ffmpeg_utils import ffmpeg_available


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _version(dist_name: str) -> str | None:
    try:
        from importlib.metadata import version

        return version(dist_name)
    except Exception:  # noqa: BLE001
        return None


def get_capabilities(settings: dict | None = None) -> dict:
    settings = settings or repo.get_settings()
    ffmpeg = ffmpeg_available()
    cuda_devices = 0
    cuda_error = None
    try:
        import ctranslate2  # type: ignore

        cuda_devices = int(ctranslate2.get_cuda_device_count())
    except Exception as exc:  # noqa: BLE001
        cuda_error = str(exc)
    torch_cuda = False
    torch_version = None
    try:
        import torch  # type: ignore

        torch_version = torch.__version__
        torch_cuda = bool(torch.cuda.is_available())
    except Exception:  # noqa: BLE001
        pass
    gpu_name = None
    if torch_cuda:
        try:
            import torch  # type: ignore

            gpu_name = torch.cuda.get_device_name(0)
        except Exception:  # noqa: BLE001
            gpu_name = None

    disk = shutil.disk_usage(TEMP_DIR)
    llm = LocalLLM(settings)
    llm_status = llm.status(force=True)
    transformers_installed = _has_module("transformers")
    pyannote_installed = _has_module("pyannote.audio")
    mediapipe_installed = _has_module("mediapipe")

    return {
        "ffmpeg": ffmpeg,
        "speech": {
            "faster_whisper": _version("faster-whisper") or ("installed" if _has_module("faster_whisper") else None),
            "vad": "Silero VAD (ONNX bundled with Faster-Whisper)",
            "cached_models": sorted(p.name for p in (MODELS_DIR / "whisper").glob("*")) if (MODELS_DIR / "whisper").exists() else [],
        },
        "vision": {
            "opencv": _version("opencv-python") or _version("opencv-python-headless") or ("installed" if _has_module("cv2") else None),
            "scene_detection": "PySceneDetect" if _has_module("scenedetect") else "frame-difference fallback",
            "scene_detection_version": _version("scenedetect"),
            "face_detection": "MediaPipe" if mediapipe_installed else "OpenCV Haar cascade (fallback; MediaPipe is optional and not installed)",
            "mediapipe_installed": mediapipe_installed,
        },
        "audio_classifier": {
            "enabled": bool(settings.get("audio_classifier_enabled")),
            "transformers_installed": transformers_installed,
            "transformers_version": _version("transformers"),
            "model": settings.get("audio_classifier_model"),
            "note": "Optional Hugging Face AST audio classifier. Turn it on in Settings after installing requirements-optional.txt and the model. Acoustic signals and Silero VAD always run." if transformers_installed else "Transformers is not installed. ClipForge AI uses acoustic reaction signals and Silero VAD instead. Install requirements-optional.txt to enable this option.",
        },
        "diarization": {
            "enabled": bool(settings.get("diarization_enabled")),
            "installed": pyannote_installed,
            "hf_token_present": bool(os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN")),
            "note": "Optional pyannote.audio speaker diarization needs the optional package and a free Hugging Face token for the gated model. Without it, ClipForge AI tracks the main face and speaker changes by visual continuity." if not (pyannote_installed and (os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN"))) else "pyannote.audio is installed and a Hugging Face token is present.",
        },
        "llm": llm_status,
        "yt_dlp": _version("yt-dlp") or ("installed" if _has_module("yt_dlp") else None),
        "gpu": {
            "ctranslate2_cuda_devices": cuda_devices,
            "torch_cuda": torch_cuda,
            "torch_version": torch_version,
            "gpu_name": gpu_name,
            "cuda_error": cuda_error,
            "note": "Faster-Whisper uses CTranslate2 and tries CUDA first in auto mode, then falls back to CPU if CUDA libraries are missing." if cuda_devices else "No usable CUDA device was found for CTranslate2; transcription runs on CPU.",
        },
        "disk": {
            "free_gb": round(disk.free / (1024 ** 3), 2),
            "total_gb": round(disk.total / (1024 ** 3), 2),
        },
        "python": sys.version.split()[0],
        "platform": sys.platform,
    }
