"""Audio analysis: loudness changes, excitement, reactions and voice activity.

Loudness alone is never treated as quality. The reaction signal combines sudden onset,
local variation, spectral flux and optional classifiers.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from ai_engine.audio_analysis.audio_classifier import classify_windows
from ai_engine.audio_analysis.vad import detect_speech, energy_fallback_segments
from ai_engine.types import Word

SAMPLE_RATE = 16000


def load_wav_mono_16k(path: str | Path) -> tuple[np.ndarray, float]:
    with wave.open(str(path), "rb") as wav:
        rate = wav.getframerate()
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        frames = wav.getnframes()
        raw = wav.readframes(frames)
    if width != 2:
        raise ValueError("Expected 16-bit PCM audio")
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    duration = frames / float(rate) if rate else 0.0
    if rate != SAMPLE_RATE:
        # The pipeline always extracts 16 kHz. This is a safety net for unusual wave files.
        target_len = int(round(duration * SAMPLE_RATE))
        x_old = np.linspace(0, 1, len(audio), endpoint=False)
        x_new = np.linspace(0, 1, target_len, endpoint=False)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)
    return audio, duration


def _robust_norm(values: np.ndarray, low_pct: float = 5.0, high_pct: float = 95.0) -> np.ndarray:
    if values.size == 0:
        return values
    low, high = np.percentile(values, [low_pct, high_pct])
    if high - low < 1e-9:
        return np.zeros_like(values, dtype=np.float32)
    return np.clip((values - low) / (high - low), 0.0, 1.0).astype(np.float32)


def _smooth(values: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0 or values.size < 3:
        return values.astype(np.float32)
    kernel = np.hanning(radius * 2 + 1).astype(np.float32)
    kernel /= kernel.sum()
    padded = np.pad(values.astype(np.float32), (radius, radius), mode="edge")
    return np.convolve(padded, kernel, mode="valid").astype(np.float32)


def _speech_bins(n_bins: int, step: float, segments: list[tuple[float, float]]) -> np.ndarray:
    speech = np.zeros(n_bins, dtype=np.float32)
    for s, e in segments:
        first = max(0, int(np.floor(s / step)))
        last = min(n_bins - 1, int(np.floor((e - 1e-6) / step)))
        for idx in range(first, last + 1):
            bin_s, bin_e = idx * step, (idx + 1) * step
            overlap = max(0.0, min(e, bin_e) - max(s, bin_s))
            speech[idx] = max(speech[idx], min(1.0, overlap / step))
    return speech


def analyze_audio(
    wav_path: str | Path,
    *,
    duration: float | None = None,
    words: list[Word] | None = None,
    quality: str = "balanced",
    audio_classifier_enabled: bool = False,
    audio_classifier_model: str = "MIT/ast-finetuned-audioset-10-10-0.4593",
) -> dict:
    audio, wav_duration = load_wav_mono_16k(wav_path)
    duration = float(duration or wav_duration)
    step = 0.5 if quality != "fast" else 0.75
    n_bins = max(1, int(np.ceil(duration / step)))
    warnings: list[str] = []

    rms_db = np.full(n_bins, -90.0, dtype=np.float32)
    peak_db = np.full(n_bins, -90.0, dtype=np.float32)
    zcr = np.zeros(n_bins, dtype=np.float32)
    centroid = np.zeros(n_bins, dtype=np.float32)
    high_ratio = np.zeros(n_bins, dtype=np.float32)
    flux = np.zeros(n_bins, dtype=np.float32)

    window = np.hanning(1024).astype(np.float32)
    freqs = np.fft.rfftfreq(1024, 1.0 / SAMPLE_RATE)
    high_mask = freqs >= 2000.0
    total_samples = len(audio)
    for idx in range(n_bins):
        s = int(idx * step * SAMPLE_RATE)
        e = min(total_samples, int((idx + 1) * step * SAMPLE_RATE))
        if e - s < 256:
            continue
        chunk = audio[s:e].astype(np.float32)
        # Waveform level
        rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
        peak = float(np.max(np.abs(chunk)))
        rms_db[idx] = 20.0 * np.log10(max(rms, 1e-7))
        peak_db[idx] = 20.0 * np.log10(max(peak, 1e-7))
        zcr[idx] = float(np.mean(np.abs(np.diff(np.signbit(chunk).astype(np.int8)))))
        # Short-time spectral features inside the bin
        if len(chunk) >= 1024:
            hop = 512
            starts = np.arange(0, len(chunk) - 1024 + 1, hop)
            if len(starts) > 48:
                starts = starts[:: max(1, len(starts) // 48)]
            frames = np.stack([chunk[p:p + 1024] * window for p in starts])
            spec = np.abs(np.fft.rfft(frames, axis=1)).astype(np.float32)
            power = spec ** 2
            mag_sum = np.sum(spec, axis=1) + 1e-9
            centroid[idx] = float(np.mean(np.sum(spec * freqs[None, :], axis=1) / mag_sum) / (SAMPLE_RATE / 2.0))
            high_ratio[idx] = float(np.mean(np.sum(power[:, high_mask], axis=1) / (np.sum(power, axis=1) + 1e-9)))
            if len(spec) > 1:
                diff = np.maximum(0.0, spec[1:] - spec[:-1])
                flux[idx] = float(np.mean(np.sum(diff, axis=1) / (mag_sum[1:] + 1e-9)))
        else:
            spec = np.abs(np.fft.rfft(chunk * window[:len(chunk)], n=1024))
            mag_sum = float(np.sum(spec)) + 1e-9
            centroid[idx] = float(np.sum(spec * freqs) / mag_sum / (SAMPLE_RATE / 2.0))
            power = spec ** 2
            high_ratio[idx] = float(np.sum(power[high_mask]) / (np.sum(power) + 1e-9))

    # Normalised loudness (relative to the video's own range)
    base_db = float(np.percentile(rms_db, 15))
    top_db = float(np.percentile(rms_db, 98))
    loudness = np.clip((rms_db - max(base_db, -60.0)) / max(1.0, top_db - max(base_db, -60.0)), 0.0, 1.0).astype(np.float32)
    # Local deviation from a slow moving median (whoosh, shout, sudden laugh)
    win = max(5, int(round(8.0 / step)) | 1)
    padded = np.pad(loudness, (win // 2, win // 2), mode="edge")
    local_median = np.array([np.median(padded[i:i + win]) for i in range(n_bins)], dtype=np.float32)
    deviation = np.maximum(0.0, loudness - local_median)
    onset_lookback = max(1, int(round(1.5 / step)))
    onset = np.zeros(n_bins, dtype=np.float32)
    for i in range(n_bins):
        lo = max(0, i - onset_lookback)
        onset[i] = max(0.0, loudness[i] - float(np.mean(loudness[lo:i])) if i > lo else 0.0)
    flux_smooth = _smooth(flux, 1)
    deviation_smooth = _smooth(deviation, 1)

    n_onset = _robust_norm(onset, 60, 99)
    n_dev = _robust_norm(deviation_smooth, 55, 99)
    n_flux = _robust_norm(flux_smooth, 55, 99)
    n_zcr = _robust_norm(zcr, 20, 98)
    # Reaction is driven by change and texture, not raw loudness.
    reaction = 0.42 * n_onset + 0.33 * n_dev + 0.25 * n_flux
    reaction = np.clip(_smooth(reaction, 1), 0.0, 1.0)
    reaction_norm = _robust_norm(reaction, 30, 99.5)

    # Voice activity via Silero VAD
    vad_segments, vad_warnings = detect_speech(audio)
    warnings.extend(vad_warnings)
    fallback_used = False
    if not vad_segments:
        fallback_used = True
        if words:
            merged: list[tuple[float, float]] = []
            for w in sorted(words, key=lambda x: x.start):
                if merged and w.start - merged[-1][1] < 0.6:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], w.end))
                else:
                    merged.append((w.start, w.end))
            vad_segments = merged
            if not vad_warnings:
                warnings.append("Silero VAD found no speech; speech spans were derived from transcript timestamps.")
        else:
            vad_segments = energy_fallback_segments(audio)

    speech = _speech_bins(n_bins, step, vad_segments)
    speech_ratio = float(np.mean(speech > 0.15)) if n_bins else 0.0

    # Optional Transformers classifier around the strongest reaction peaks.
    times = (np.arange(n_bins, dtype=np.float32) + 0.5) * step
    peak_order = np.argsort(reaction_norm)[::-1]
    selected_centers: list[float] = []
    for idx in peak_order:
        if len(selected_centers) >= 6:
            break
        if reaction_norm[idx] < 0.35:
            break
        t = float(times[idx])
        if all(abs(t - other) > 8.0 for other in selected_centers):
            selected_centers.append(round(t, 2))
    classifier_events: list[dict] = []
    classifier_status = "disabled"
    if audio_classifier_enabled:
        events, warning = classify_windows(audio, selected_centers, audio_classifier_model)
        classifier_events = events
        classifier_status = "used" if not warning else "unavailable"
        if warning:
            warnings.append(warning)
        for event in events:
            idx = int(min(n_bins - 1, max(0, round(event["time"] / step - 0.5))))
            boost = min(1.0, float(event["score"]))
            reaction_norm[idx] = max(float(reaction_norm[idx]), float(0.45 + 0.55 * boost))
        reaction_norm = _smooth(reaction_norm.astype(np.float32), 1)

    # Reaction peaks, spaced apart, used to anchor candidate moments.
    peak_indices: list[int] = []
    sorted_indices = np.argsort(reaction_norm)[::-1]
    threshold = max(0.42, float(np.percentile(reaction_norm, 78)))
    min_sep = max(1, int(round(6.0 / step)))
    for idx in sorted_indices:
        if len(peak_indices) >= 40 or float(reaction_norm[idx]) < threshold:
            break
        if all(abs(int(idx) - other) >= min_sep for other in peak_indices):
            peak_indices.append(int(idx))
    peak_indices.sort()
    audio_peaks = [
        {"time": round(float(times[i]), 2), "value": round(float(reaction_norm[i]), 3)}
        for i in peak_indices
    ]

    return {
        "step": step,
        "duration": round(duration, 3),
        "bins": n_bins,
        "energy": [round(float(v), 4) for v in loudness],
        "peak_db": [round(float(v), 2) for v in peak_db],
        "reaction": [round(float(v), 4) for v in reaction_norm],
        "flux": [round(float(v), 4) for v in _robust_norm(flux_smooth, 30, 99)],
        "onset": [round(float(v), 4) for v in n_onset],
        "speech": [round(float(v), 4) for v in speech],
        "vad_segments": [[round(a, 3), round(b, 3)] for a, b in vad_segments],
        "speech_ratio": round(speech_ratio, 4),
        "audio_peaks": audio_peaks,
        "classifier": {
            "status": classifier_status,
            "events": classifier_events,
            "model": audio_classifier_model if audio_classifier_enabled else None,
        },
        "vad_fallback": fallback_used,
        "warnings": warnings,
        "stats": {
            "loudness_p10_db": round(float(np.percentile(rms_db, 10)), 2),
            "loudness_p95_db": round(float(np.percentile(rms_db, 95)), 2),
            "noise_floor_db": round(float(np.percentile(rms_db, 5)), 2),
        },
    }
