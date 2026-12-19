"""Silero VAD wrapper. Uses the ONNX Silero model bundled with Faster-Whisper."""
from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16000


def detect_speech(
    audio: np.ndarray,
    *,
    chunk_seconds: float = 300.0,
    threshold: float = 0.5,
) -> tuple[list[tuple[float, float]], list[str]]:
    """Return (speech_segments, warnings). Each segment is (start, end) in seconds."""
    warnings: list[str] = []
    segments: list[tuple[float, float]] = []
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps  # type: ignore

        options = VadOptions(
            threshold=threshold,
            min_speech_duration_ms=250,
            max_speech_duration_s=float("inf"),
            min_silence_duration_ms=300,
            speech_pad_ms=120,
        )
        total = len(audio)
        chunk_samples = int(chunk_seconds * SAMPLE_RATE)
        for start in range(0, total, chunk_samples):
            chunk = audio[start:start + chunk_samples]
            if len(chunk) < int(0.3 * SAMPLE_RATE):
                continue
            items = get_speech_timestamps(chunk, vad_options=options, sampling_rate=SAMPLE_RATE)
            offset = start / SAMPLE_RATE
            for item in items:
                s = float(item["start"]) / SAMPLE_RATE + offset
                e = float(item["end"]) / SAMPLE_RATE + offset
                if e > s:
                    segments.append((s, e))
        # Merge neighbours that are very close (often split at chunk edges).
        merged: list[tuple[float, float]] = []
        for s, e in sorted(segments):
            if merged and s - merged[-1][1] < 0.35:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        segments = merged
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"Silero VAD was unavailable ({type(exc).__name__}); speech timing falls back to transcript words.")
    return segments, warnings


def energy_fallback_segments(audio: np.ndarray, step: float = 0.25, threshold_db: float = -38.0) -> list[tuple[float, float]]:
    """Simple threshold-based activity spans used only if VAD and transcript words are both missing."""
    if len(audio) == 0:
        return []
    n = int(step * SAMPLE_RATE)
    active: list[tuple[float, float]] = []
    for start in range(0, len(audio), n):
        chunk = audio[start:start + n]
        if len(chunk) == 0:
            continue
        rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
        db = 20.0 * np.log10(max(rms, 1e-7))
        if db > threshold_db and np.sqrt(np.mean(chunk ** 2)) > 0.004:
            active.append((start / SAMPLE_RATE, min(len(audio), start + n) / SAMPLE_RATE))
    merged: list[tuple[float, float]] = []
    for s, e in active:
        if merged and s - merged[-1][1] < 0.5:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged
