"""Chunk-based speech transcription with Faster-Whisper and Silero VAD."""
from __future__ import annotations

import gc
import logging
import os
import threading
import time
import wave
from pathlib import Path
from typing import Callable

import numpy as np

from ai_engine.types import Word
from ai_engine.transcription.segments import merge_word_timestamps
from backend.core.config import MODELS_DIR
from backend.core.errors import ModelUnavailableError, TranscriptionError

logger = logging.getLogger("clipforge.transcription")

SAMPLE_RATE = 16000
CHUNK_SECONDS = {"fast": 600.0, "balanced": 480.0, "quality": 300.0}
BEAM_SIZE = {"fast": 2, "balanced": 5, "quality": 5}
OVERLAP_SECONDS = 1.5

_model_cache: dict[tuple, object] = {}
_model_lock = threading.Lock()
# A CUDA failure at runtime should not cost time on every chunk.
_cuda_broken = False


def _compute_type(device: str) -> str:
    return "float16" if device == "cuda" else "int8"


def _rss_mb() -> float:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024.0, 1)
    except OSError:
        pass
    return 0.0


def _cpu_threads() -> int:
    """Limit CPU threads with CLIPFORGE_CPU_THREADS.

    Small CPU quotas (for example Render's free 0.1 CPU) run faster and use
    less memory with one thread instead of many competing threads.
    """
    raw = os.getenv("CLIPFORGE_CPU_THREADS", "").strip()
    if raw:
        try:
            return max(1, min(64, int(raw)))
        except ValueError:
            pass
    return max(1, min(8, (os.cpu_count() or 4)))


def cuda_available() -> bool:
    try:
        import ctranslate2  # type: ignore

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001
        return False


def resolve_device(requested: str = "auto") -> str:
    requested = (requested or "auto").lower()
    if requested == "cuda":
        return "cuda" if cuda_available() else "cpu"
    if requested == "cpu":
        return "cpu"
    return "cuda" if cuda_available() and not _cuda_broken else "cpu"


def _load_model(model_name: str, device: str):
    global _cuda_broken
    key = (model_name, device, _compute_type(device))
    with _model_lock:
        if key in _model_cache:
            return _model_cache[key]
        logger.info("Importing faster-whisper (RSS %.1f MB)", _rss_mb())
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailableError(
                "Faster-Whisper is not installed in this Python environment.",
                hint="Run the setup step in START_CLIPFORGE.bat to install backend requirements.",
                details=str(exc),
            ) from exc
        model_dir = MODELS_DIR / "whisper"
        model_dir.mkdir(parents=True, exist_ok=True)
        logger.info(
            "Loading Whisper model '%s' on %s (threads=%d, cpu_count=%s, RSS %.1f MB)",
            model_name, device, _cpu_threads(), os.cpu_count(), _rss_mb(),
        )
        load_started = time.time()
        try:
            model = WhisperModel(
                model_name,
                device=device,
                compute_type=_compute_type(device),
                download_root=str(model_dir),
                cpu_threads=_cpu_threads(),
                num_workers=1,
            )
        except Exception as exc:  # noqa: BLE001
            message = str(exc).lower()
            if device == "cuda":
                _cuda_broken = True
                return _load_model(model_name, "cpu")
            if any(k in message for k in ("download", "connection", "huggingface", "offline", "repository", "401", "404", "network")):
                raise ModelUnavailableError(
                    f"The Whisper model '{model_name}' could not be downloaded.",
                    hint="The first run downloads a free model from Hugging Face. Check your internet connection, or pick a smaller model in Settings.",
                    details=str(exc),
                ) from exc
            raise ModelUnavailableError(
                f"The Whisper model '{model_name}' could not be loaded.", details=str(exc)
            ) from exc
        logger.info("Whisper model '%s' loaded in %.2fs (RSS %.1f MB)", model_name, time.time() - load_started, _rss_mb())
        _model_cache[key] = model
        return model


def _read_wav_chunks(path: Path, chunk_seconds: float, overlap: float):
    """Yield (chunk_index, read_start, read_end, audio_float32, total_chunks, total_duration)."""
    with wave.open(str(path), "rb") as wav:
        rate = wav.getframerate()
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        total_frames = wav.getnframes()
        if rate != SAMPLE_RATE or channels != 1 or width != 2:
            raise TranscriptionError("The extracted audio has an unexpected WAV format.")
        duration = total_frames / float(rate)
        total_chunks = max(1, int(np.ceil(duration / chunk_seconds)))
        step_frames = int(round(chunk_seconds * rate))
        overlap_frames = int(round(overlap * rate))
        for index in range(total_chunks):
            core_start = index * step_frames
            core_end = min(total_frames, core_start + step_frames)
            read_start = max(0, core_start - overlap_frames)
            read_end = min(total_frames, core_end + overlap_frames)
            wav.setpos(read_start)
            data = wav.readframes(read_end - read_start)
            audio = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            yield index, read_start / rate, read_end / rate, audio, total_chunks, duration, core_start / rate, core_end / rate


def _pseudo_words(text: str, start: float, end: float) -> list[Word]:
    """Fallback when a segment has no word timestamps: distribute by character length."""
    pieces = [p for p in text.strip().split() if p]
    if not pieces:
        return []
    weights = [max(1, len(p)) for p in pieces]
    total = float(sum(weights))
    cursor = start
    words: list[Word] = []
    for piece, weight in zip(pieces, weights):
        span = (end - start) * (weight / total)
        words.append(Word(cursor, min(end, cursor + span), piece, 0.0))
        cursor += span
    return words


def _segment_to_dict(seg, read_start: float, core_start: float, core_end: float, ownership_pad: float) -> dict | None:
    raw_start = float(seg.start) + read_start
    raw_end = float(seg.end) + read_start
    center = (raw_start + raw_end) / 2.0
    if center < core_start - ownership_pad or center >= core_end + ownership_pad:
        return None
    if raw_end <= raw_start:
        raw_end = raw_start + 0.2
    seg_words = getattr(seg, "words", None) or []
    words: list[Word] = []
    for w in seg_words:
        text = (getattr(w, "word", "") or "").strip()
        if not text:
            continue
        start = float(getattr(w, "start", raw_start)) + read_start
        end = float(getattr(w, "end", start + 0.1)) + read_start
        end = max(end, start + 0.04)
        words.append(Word(round(start, 3), round(end, 3), text, float(getattr(w, "probability", 0.0) or 0.0)))
    text = (getattr(seg, "text", "") or "").strip()
    if not words and text:
        words = _pseudo_words(text, raw_start, raw_end)
    return {
        "start": round(raw_start, 3),
        "end": round(raw_end, 3),
        "text": text,
        "words": words,
        "avg_logprob": float(getattr(seg, "avg_logprob", 0.0) or 0.0),
        "no_speech_prob": float(getattr(seg, "no_speech_prob", 0.0) or 0.0),
    }


def _transcribe_with_fallback(model_name: str, device: str, try_cuda: bool) -> tuple[object, str]:
    """Load a model, trying CUDA only when the resolved device is CUDA."""
    global _cuda_broken
    if device == "cuda" and try_cuda and not _cuda_broken:
        try:
            return _load_model(model_name, "cuda"), "cuda"
        except ModelUnavailableError:
            _cuda_broken = True
    return _load_model(model_name, "cpu"), "cpu"


def _transcribe_chunk(model, audio: np.ndarray, *, language: str | None, initial_prompt: str | None, quality: str):
    kwargs = {
        "language": language,
        "beam_size": BEAM_SIZE.get(quality, 5),
        "word_timestamps": True,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 350, "speech_pad_ms": 180},
        "condition_on_previous_text": bool(initial_prompt),
        "no_speech_threshold": 0.65,
        "hallucination_silence_threshold": 2.0,
        "chunk_length": 30,
        "log_progress": False,
    }
    if initial_prompt:
        kwargs["initial_prompt"] = initial_prompt[-220:]
    segments, info = model.transcribe(audio, **kwargs)
    materialized = list(segments)  # generator: transcription happens while iterating
    return materialized, info


def transcribe_wav(
    wav_path: str | Path,
    *,
    model_name: str = "base",
    language: str | None = None,
    requested_device: str = "auto",
    quality: str = "balanced",
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict:
    """Transcribe a 16 kHz mono WAV file in bounded chunks.

    Returns a JSON-serializable dict with words, segments, language and diagnostics.
    """
    global _cuda_broken
    wav_path = Path(wav_path)
    if not wav_path.exists() or wav_path.stat().st_size <= 44:
        raise TranscriptionError("The extracted audio file is missing or empty.")
    quality = quality if quality in CHUNK_SECONDS else "balanced"
    chunk_seconds = CHUNK_SECONDS[quality]
    language = None if not language or language.lower() == "auto" else language.lower()
    want_cuda = (requested_device or "auto").lower() in ("auto", "cuda")
    model, actual_device = _transcribe_with_fallback(model_name, resolve_device(requested_device), want_cuda)
    warnings: list[str] = []
    if (requested_device or "auto").lower() == "cuda" and actual_device != "cuda":
        warnings.append("CUDA was requested but is not usable; transcription runs on CPU.")

    all_segments: list[dict] = []
    previous_text = ""
    detected_language = language
    language_probability = 0.0
    total_chunks = 1
    total_duration = 0.0
    started = time.time()

    try:
        for index, read_start, read_end, audio, total_chunks, total_duration, core_start, core_end in _read_wav_chunks(
            wav_path, chunk_seconds, OVERLAP_SECONDS
        ):
            if progress_cb:
                progress_cb(min(0.99, index / max(1, total_chunks)), f"Transcribing part {index + 1} of {total_chunks}")
            if len(audio) < int(0.25 * SAMPLE_RATE):
                continue
            attempts = 0
            while True:
                attempts += 1
                try:
                    segments, info = _transcribe_chunk(
                        model, audio, language=detected_language, initial_prompt=previous_text if index > 0 else None, quality=quality,
                    )
                    break
                except Exception as exc:  # noqa: BLE001
                    message = str(exc).lower()
                    cuda_issue = actual_device == "cuda" and any(k in message for k in ("cuda", "cublas", "cudnn", "library", "driver", "device"))
                    if cuda_issue and attempts == 1:
                        _cuda_broken = True
                        warnings.append("GPU transcription failed, so ClipForge AI switched to CPU.")
                        model = _load_model(model_name, "cpu")
                        actual_device = "cpu"
                        continue
                    if any(k in message for k in ("download", "connection", "huggingface", "repository")):
                        raise ModelUnavailableError(
                            f"The Whisper model '{model_name}' is not available locally.",
                            details=str(exc),
                        ) from exc
                    raise TranscriptionError(
                        "Speech transcription failed while reading the audio.", details=str(exc)
                    ) from exc
            if detected_language is None:
                detected_language = getattr(info, "language", None) or language
                language_probability = float(getattr(info, "language_probability", 0.0) or 0.0)
            chunk_segments: list[dict] = []
            for seg in segments:
                item = _segment_to_dict(seg, read_start, core_start, core_end, OVERLAP_SECONDS / 2.0)
                if item and item["text"]:
                    chunk_segments.append(item)
            # De-duplicate segments repeated at a chunk seam.
            existing_starts = {(round(s["start"], 1), s["text"].strip().lower()) for s in all_segments[-8:]}
            kept = [s for s in chunk_segments if (round(s["start"], 1), s["text"].strip().lower()) not in existing_starts]
            all_segments.extend(kept)
            tail = " ".join(s["text"] for s in kept[-3:]).strip()
            if tail:
                previous_text = (previous_text + " " + tail)[-500:]
    except (TranscriptionError, ModelUnavailableError):
        raise

    all_segments.sort(key=lambda s: s["start"])
    word_groups = [s["words"] for s in all_segments]
    words = merge_word_timestamps(word_groups)
    # Clamp all timings to the real media duration.
    for word in words:
        word.start = round(max(0.0, min(word.start, total_duration)), 3)
        word.end = round(max(word.start + 0.04, min(word.end, total_duration)), 3)
    if total_duration <= 0:
        any_wav = list(_read_wav_chunks(wav_path, chunk_seconds, OVERLAP_SECONDS))
        total_duration = any_wav[-1][5] if any_wav else 0.0
    serial_segments = [
        {"start": s["start"], "end": s["end"], "text": s["text"], "avg_logprob": round(s["avg_logprob"], 3), "no_speech_prob": round(s["no_speech_prob"], 3)}
        for s in all_segments
    ]
    text = " ".join(s["text"] for s in serial_segments).strip()
    if progress_cb:
        elapsed = time.time() - started
        progress_cb(1.0, f"Transcription complete in {elapsed:.1f}s" if text else "No clear speech found")
    gc.collect()
    return {
        "language": detected_language or "unknown",
        "language_probability": round(language_probability, 3),
        "words": [w.to_dict() for w in words],
        "segments": serial_segments,
        "text": text,
        "has_speech": bool(words) and len(text.strip()) >= 2,
        "duration": round(total_duration, 3),
        "device": actual_device,
        "model": model_name,
        "chunks": total_chunks,
        "warnings": warnings,
        "elapsed_seconds": round(time.time() - started, 2),
    }
