"""Score weights and normalisation."""
from __future__ import annotations

from backend.core.config import DEFAULT_WEIGHTS

WEIGHT_KEYS = list(DEFAULT_WEIGHTS.keys())
WEIGHT_LABELS = {
    "hook": "Hook strength",
    "entertainment": "Entertainment value",
    "emotional": "Emotional intensity",
    "unexpected": "Unexpectedness",
    "shareable": "Shareability",
    "context": "Context independence",
    "quality": "Audio and visual quality",
}


def normalize_weights(weights: dict | None) -> dict[str, float]:
    """Return weights as fractions that sum to 1.0. Invalid values fall back to defaults."""
    merged: dict[str, float] = {}
    for key in WEIGHT_KEYS:
        raw = (weights or {}).get(key, DEFAULT_WEIGHTS[key])
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = float(DEFAULT_WEIGHTS[key])
        if value < 0 or value != value:
            value = 0.0
        merged[key] = value
    total = sum(merged.values())
    if total <= 0:
        merged = {key: float(DEFAULT_WEIGHTS[key]) for key in WEIGHT_KEYS}
        total = sum(merged.values())
    return {key: merged[key] / total for key in WEIGHT_KEYS}
