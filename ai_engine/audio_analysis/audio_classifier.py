"""Optional audio event classification with a Hugging Face Transformers model.

Enabled only when the user turns it on in Settings and the optional packages are installed.
The AST AudioSet model recognises classes such as Laughter, Applause, Cheering and Shouting.
If it is unavailable, the analyzer keeps working with acoustic signals and returns a warning.
"""
from __future__ import annotations

import threading
from typing import Any

import numpy as np

SAMPLE_RATE = 16000
RELEVANT = ("laugh", "giggle", "chuckle", "applause", "clap", "cheer", "shout", "scream", "crowd", "whoop", "yell")

_pipeline_cache: dict[str, Any] = {}
_lock = threading.Lock()
_load_error: str | None = None


def classifier_available() -> bool:
    try:
        import transformers  # noqa: F401
        import torch  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _get_pipeline(model_name: str):
    global _load_error
    with _lock:
        if model_name in _pipeline_cache:
            return _pipeline_cache[model_name]
        if _load_error:
            raise RuntimeError(_load_error)
        try:
            from transformers import pipeline  # type: ignore

            pipe = pipeline("audio-classification", model=model_name, top_k=8)
            _pipeline_cache[model_name] = pipe
            return pipe
        except Exception as exc:  # noqa: BLE001
            _load_error = f"Audio classifier could not be loaded: {exc}"
            raise RuntimeError(_load_error) from exc


def classify_windows(audio: np.ndarray, centers: list[float], model_name: str, window_seconds: float = 5.0) -> tuple[list[dict], str | None]:
    """Classify short windows around audio peaks. Returns (events, warning)."""
    if not centers:
        return [], None
    if not classifier_available():
        return [], "Transformers is not installed, so the optional audio event classifier was skipped."
    try:
        pipe = _get_pipeline(model_name)
    except Exception as exc:  # noqa: BLE001
        return [], str(exc)
    events: list[dict] = []
    half = window_seconds / 2.0
    for center in centers:
        s = max(0, int((center - half) * SAMPLE_RATE))
        e = min(len(audio), int((center + half) * SAMPLE_RATE))
        if e - s < int(1.0 * SAMPLE_RATE):
            continue
        clip = audio[s:e].astype(np.float32)
        try:
            predictions = pipe({"raw": clip, "sampling_rate": SAMPLE_RATE})
        except Exception as exc:  # noqa: BLE001
            return events, f"Audio classifier inference failed: {exc}"
        relevant = []
        for pred in predictions or []:
            label = str(pred.get("label", ""))
            if any(term in label.lower() for term in RELEVANT):
                relevant.append({"label": label, "score": round(float(pred.get("score", 0.0)), 3)})
        if relevant:
            best = max(item["score"] for item in relevant)
            events.append({
                "time": round(float(center), 2),
                "score": round(float(best), 3),
                "labels": relevant[:3],
            })
    return events, None
