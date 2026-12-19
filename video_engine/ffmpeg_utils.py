"""FFmpeg and FFprobe discovery plus small process helpers."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from backend.core.config import ROOT_DIR
from backend.core.errors import FFmpegMissingError

_lock = threading.Lock()
_binaries: dict[str, str] | None = None
_creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _candidate_paths(name: str) -> list[Path]:
    exe = f"{name}.exe" if os.name == "nt" else name
    candidates = [
        ROOT_DIR / "tools" / "ffmpeg" / "bin" / exe,
        ROOT_DIR / ".venv" / "Lib" / "site-packages" / "static_ffmpeg" / "bin" / "win32" / exe,
        Path(sys.prefix) / "Lib" / "site-packages" / "static_ffmpeg" / "bin" / "win32" / exe,
    ]
    return candidates


def _find_one(name: str) -> str | None:
    env_key = "FFMPEG_BINARY" if name == "ffmpeg" else "FFPROBE_BINARY"
    if os.getenv(env_key) and Path(os.environ[env_key]).exists():
        return os.environ[env_key]
    for candidate in _candidate_paths(name):
        if candidate.exists():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    return None


def get_binaries(force_refresh: bool = False) -> dict[str, str]:
    """Return ffmpeg and ffprobe paths. Tries the bundled static-ffmpeg download if needed."""
    global _binaries
    if _binaries is not None and not force_refresh:
        return _binaries
    with _lock:
        if _binaries is not None and not force_refresh:
            return _binaries
        ffmpeg = _find_one("ffmpeg")
        ffprobe = _find_one("ffprobe")
        if not ffmpeg or not ffprobe:
            try:
                import static_ffmpeg  # type: ignore

                static_ffmpeg.add_paths()
            except Exception:
                pass
            ffmpeg = ffmpeg or _find_one("ffmpeg")
            ffprobe = ffprobe or _find_one("ffprobe")
        if not ffmpeg or not ffprobe:
            raise FFmpegMissingError()
        _binaries = {"ffmpeg": ffmpeg, "ffprobe": ffprobe}
        return _binaries


def ffmpeg_available() -> dict[str, Any]:
    try:
        binaries = get_binaries()
        result = subprocess.run(
            [binaries["ffmpeg"], "-version"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=15, creationflags=_creation_flags,
        )
        version = (result.stdout or "").splitlines()[0] if result.stdout else "unknown"
        return {"available": result.returncode == 0, "ffmpeg": binaries["ffmpeg"], "ffprobe": binaries["ffprobe"], "version": version}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": str(exc)}


def run_ffmpeg(
    args: list[str],
    *,
    cwd: str | Path | None = None,
    timeout: int | None = None,
) -> subprocess.CompletedProcess:
    binaries = get_binaries()
    command = [binaries["ffmpeg"], "-hide_banner", "-nostdin", "-y", *args]
    return subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=_creation_flags,
    )


def run_ffprobe(args: list[str], *, timeout: int = 60) -> subprocess.CompletedProcess:
    binaries = get_binaries()
    return subprocess.run(
        [binaries["ffprobe"], "-v", "error", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=_creation_flags,
    )


def tail_text(text: str, limit: int = 1200) -> str:
    text = (text or "").strip()
    return text[-limit:] if len(text) > limit else text


def require_ffmpeg() -> dict[str, str]:
    return get_binaries()
