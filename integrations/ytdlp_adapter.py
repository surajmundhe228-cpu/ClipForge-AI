"""yt-dlp based source adapters. They only use public, non-authenticated access."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable

import yt_dlp

from backend.core.errors import DownloadError, FileTooLargeError, SourceAccessError
from integrations.base import SourceAdapter, SourceInfo, friendly_ytdlp_error, safe_int

_ytdlp_lock = threading.Lock()


def _base_opts() -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 25,
        "retries": 3,
        "extractor_retries": 2,
        "windowsfilenames": True,
        "nocheckcertificate": False,
        "cachedir": False,
    }


DOWNLOAD_FORMAT = (
    "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/"
    "bestvideo[height<=1080][ext=mp4]+bestaudio/"
    "bestvideo[height<=1080]+bestaudio/"
    "best[height<=1080][ext=mp4]/best[height<=1080]/best"
)


class YtDlpAdapter(SourceAdapter):
    platform_name = "Generic"

    def _info_opts(self, url: str) -> dict:
        return {**_base_opts(), "skip_download": True}

    def _download_opts(self, workdir: Path, progress_cb, max_bytes: int | None) -> dict:
        holder: dict = {"too_large": False}

        def hook(status: dict) -> None:
            if status.get("status") == "downloading":
                total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
                downloaded = status.get("downloaded_bytes") or 0
                if max_bytes and downloaded > max_bytes:
                    holder["too_large"] = True
                    raise FileTooLargeError(
                        f"The download is larger than the {max_bytes / (1024 ** 3):.1f} GB limit.",
                        hint="Raise the limit in Settings, or upload a smaller file.",
                    )
                if progress_cb:
                    fraction = (downloaded / total) if total else 0.0
                    progress_cb(min(0.98, fraction), "Downloading video")
            elif status.get("status") == "finished" and progress_cb:
                progress_cb(0.99, "Merging video and audio")

        opts = {
            **_base_opts(),
            "format": DOWNLOAD_FORMAT,
            "outtmpl": os.path.join(str(workdir), "source.%(ext)s"),
            "merge_output_format": "mp4",
            "progress_hooks": [hook],
            "overwrites": True,
            "max_filesize": max_bytes or None,
            "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        }
        try:
            from video_engine.ffmpeg_utils import get_binaries

            _ffmpeg = get_binaries().get("ffmpeg")
            if _ffmpeg:
                opts["ffmpeg_location"] = str(Path(_ffmpeg).parent)
        except Exception:  # noqa: BLE001
            pass
        return opts

    def preflight(self, url: str) -> SourceInfo:
        try:
            with _ytdlp_lock:
                with yt_dlp.YoutubeDL(self._info_opts(url)) as ydl:
                    info = ydl.extract_info(url, download=False)
        except Exception as exc:  # noqa: BLE001
            raise friendly_ytdlp_error(exc) from exc
        if not isinstance(info, dict):
            raise SourceAccessError()
        if info.get("_type") == "playlist":
            entries = [e for e in (info.get("entries") or []) if e]
            if not entries:
                raise SourceAccessError("This playlist has no accessible videos.")
            info = entries[0]
        is_live = bool(info.get("is_live")) or info.get("live_status") in ("is_live", "is_upcoming")
        if is_live:
            raise SourceAccessError(
                "This is a live or upcoming stream. ClipForge AI only processes finished, saved videos.",
                hint="Use the saved VOD link after the stream ends, or upload the recording.",
            )
        formats = info.get("formats") or []
        if not formats and not info.get("url") and not info.get("webpage_url"):
            raise SourceAccessError("No playable public video streams were found on this page.")
        duration = info.get("duration")
        try:
            duration = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            duration = None
        return SourceInfo(
            platform=self.platform_name,
            title=(info.get("title") or "").strip()[:300],
            uploader=(info.get("uploader") or info.get("channel") or "").strip()[:200],
            duration=duration,
            webpage_url=info.get("webpage_url") or url,
            is_live=False,
            extractor=info.get("extractor_key") or info.get("extractor") or "",
            extra={"id": info.get("id"), "resolution": info.get("resolution")},
        )

    def download(
        self,
        url: str,
        workdir: Path,
        *,
        progress_cb: Callable[[float, str], None] | None = None,
        max_bytes: int | None = None,
    ) -> tuple[Path, SourceInfo]:
        workdir.mkdir(parents=True, exist_ok=True)
        # Remove stale partial downloads from earlier attempts.
        for pattern in ("source.*",):
            for old in workdir.glob(pattern):
                try:
                    old.unlink()
                except OSError:
                    pass
        if progress_cb:
            progress_cb(0.01, "Reading video information")
        try:
            with _ytdlp_lock:
                opts = self._download_opts(workdir, progress_cb, max_bytes)
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=True)
        except (FileTooLargeError, DownloadError):
            raise
        except Exception as exc:  # noqa: BLE001
            text = str(exc).lower()
            if "max-filesize" in text or "larger than max-filesize" in text or "file is larger than max-filesize" in text:
                raise FileTooLargeError(
                    "The video is larger than the configured size limit.",
                    hint="Raise the limit in Settings, or upload a smaller file.",
                ) from exc
            raise friendly_ytdlp_error(exc) from exc
        if not isinstance(info, dict):
            raise DownloadError()
        if info.get("_type") == "playlist":
            entries = [e for e in (info.get("entries") or []) if e]
            info = entries[0] if entries else {}
        files = sorted(
            [p for p in workdir.glob("source.*") if p.suffix.lower() not in (".part", ".ytdl", ".json") and p.is_file()],
            key=lambda p: p.stat().st_size, reverse=True,
        )
        if not files or files[0].stat().st_size < 1024:
            raise DownloadError("The download finished but no video file was created.")
        path = files[0]
        if max_bytes and path.stat().st_size > max_bytes:
            try:
                path.unlink()
            except OSError:
                pass
            raise FileTooLargeError(f"The video is larger than the {max_bytes / (1024 ** 3):.1f} GB limit.")
        dur = info.get("duration")
        try:
            dur = float(dur) if dur is not None else None
        except (TypeError, ValueError):
            dur = None
        source_info = SourceInfo(
            platform=self.platform_name,
            title=(info.get("title") or "").strip()[:300],
            uploader=(info.get("uploader") or info.get("channel") or "").strip()[:200],
            duration=dur,
            webpage_url=info.get("webpage_url") or url,
            extractor=info.get("extractor_key") or info.get("extractor") or "",
        )
        if progress_cb:
            progress_cb(1.0, "Download complete")
        return path, source_info
