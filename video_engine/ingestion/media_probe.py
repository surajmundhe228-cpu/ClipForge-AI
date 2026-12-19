"""Read video metadata with FFprobe and validate the media file."""
from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

from backend.core.errors import CorruptedMediaError, UnsupportedFileError
from video_engine.ffmpeg_utils import run_ffprobe


def _parse_fps(value: str | None) -> float:
    if not value or value in ("0/0", "N/A"):
        return 0.0
    try:
        if "/" in value:
            num, den = value.split("/", 1)
            den_f = float(den)
            return float(num) / den_f if den_f else 0.0
        return float(value)
    except (ValueError, ZeroDivisionError):
        return 0.0


def _rotation_from_stream(stream: dict) -> int:
    tags = stream.get("tags") or {}
    if tags.get("rotate"):
        try:
            return int(float(tags["rotate"]))
        except (TypeError, ValueError):
            pass
    for side in stream.get("side_data_list") or []:
        if "rotation" in side:
            try:
                return int(float(side["rotation"]))
            except (TypeError, ValueError):
                pass
    return 0


def probe_media(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        raise CorruptedMediaError("The video file is missing or empty.", details=str(path))
    proc = run_ffprobe([
        "-print_format", "json", "-show_format", "-show_streams", str(path),
    ])
    if proc.returncode != 0:
        raise CorruptedMediaError(
            "FFprobe could not read this file. It may be corrupted or not a video.",
            details=(proc.stderr or "")[-800:],
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise CorruptedMediaError("FFprobe returned unreadable metadata.") from exc

    streams = data.get("streams") or []
    video = next(
        (s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")),
        None,
    )
    if video is None:
        raise UnsupportedFileError(
            "This file has no video track. Upload a video file instead of an audio file.",
        )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}

    duration = 0.0
    for raw in (fmt.get("duration"), video.get("duration")):
        try:
            duration = float(raw)
            if duration > 0:
                break
        except (TypeError, ValueError):
            continue
    if duration <= 0 or duration < 1.5:
        raise CorruptedMediaError("The video is too short or its duration cannot be read.")

    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    rotation = _rotation_from_stream(video) % 360
    if rotation in (90, 270):
        width, height = height, width
    if width <= 0 or height <= 0:
        raise CorruptedMediaError("The video dimensions are invalid.")

    fps = _parse_fps(video.get("avg_frame_rate")) or _parse_fps(video.get("r_frame_rate")) or 30.0
    if fps <= 0 or fps > 240:
        fps = 30.0
    size = path.stat().st_size
    try:
        bit_rate = int(fmt.get("bit_rate") or 0)
    except (TypeError, ValueError):
        bit_rate = 0
    tags = fmt.get("tags") or {}

    return {
        "path": str(path),
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "rotation": rotation,
        "aspect_ratio": round(width / height, 4) if height else 0.0,
        "fps": round(fps, 3),
        "video_codec": video.get("codec_name") or "unknown",
        "pix_fmt": video.get("pix_fmt") or "",
        "audio_codec": (audio or {}).get("codec_name") if audio else None,
        "audio_channels": int((audio or {}).get("channels") or 0) if audio else 0,
        "has_audio": audio is not None,
        "bit_rate": bit_rate,
        "size_bytes": size,
        "format": fmt.get("format_name") or "",
        "title": tags.get("title") or "",
    }


def media_summary(info: dict[str, Any]) -> dict[str, Any]:
    """Small metadata object stored in SQLite and returned to the UI."""
    keys = [
        "duration", "width", "height", "fps", "video_codec", "audio_codec", "has_audio",
        "size_bytes", "aspect_ratio", "title", "bit_rate", "rotation",
    ]
    return {key: info.get(key) for key in keys}
