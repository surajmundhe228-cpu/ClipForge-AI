"""Shared source adapter interface and validation helpers."""
from __future__ import annotations

import ipaddress
import os
import re
import socket
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from backend.core.errors import (
    DownloadError,
    InvalidURLError,
    SourceAccessError,
    UnsupportedFileError,
    UnsupportedPlatformError,
)
from backend.core.config import ALLOWED_UPLOAD_EXTENSIONS


@dataclass
class SourceInfo:
    platform: str
    title: str = ""
    uploader: str = ""
    duration: float | None = None
    webpage_url: str = ""
    is_live: bool = False
    extractor: str = ""
    extra: dict = field(default_factory=dict)


class SourceAdapter:
    name = "base"
    label = "Base"
    hosts: tuple[str, ...] = ()

    def can_handle(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        return any(host == h or host.endswith("." + h) for h in self.hosts)

    def preflight(self, url: str) -> SourceInfo:  # pragma: no cover - interface
        raise NotImplementedError

    def download(
        self,
        url: str,
        workdir: Path,
        *,
        progress_cb: Callable[[float, str], None] | None = None,
        max_bytes: int | None = None,
    ) -> tuple[Path, SourceInfo]:  # pragma: no cover - interface
        raise NotImplementedError


def validate_http_url(url: str, *, allow_private: bool | None = None) -> str:
    url = (url or "").strip()
    if len(url) < 8 or len(url) > 2048:
        raise InvalidURLError()
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise InvalidURLError("Only full http:// or https:// links are supported.")
    if any(ch.isspace() for ch in url):
        raise InvalidURLError("The URL contains spaces. Paste the complete link.")
    if allow_private is None:
        allow_private = os.getenv("CLIPFORGE_ALLOW_LOCAL_URLS", "").lower() in ("1", "true", "yes")
    if not allow_private:
        host = parsed.hostname.lower()
        if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
            raise InvalidURLError("Local network URLs are not accepted for security. Upload the file instead.")
        try:
            addresses = {info[4][0] for info in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))}
        except OSError:
            addresses = set()
        for addr in addresses:
            try:
                ip = ipaddress.ip_address(addr)
            except ValueError:
                continue
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise InvalidURLError("Private and local network URLs are not accepted. Upload the file instead.")
    return url


def check_upload_filename(filename: str) -> str:
    name = Path(filename or "video").name
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        supported = ", ".join(sorted(e.lstrip(".").upper() for e in ALLOWED_UPLOAD_EXTENSIONS))
        raise UnsupportedFileError(
            f"The file type '{ext or 'unknown'}' is not supported. Supported video formats: {supported}.",
            hint="Choose an MP4, MOV, MKV, WebM or AVI video file.",
        )
    return name


def friendly_ytdlp_error(exc: Exception) -> Exception:
    text = str(exc)
    lower = text.lower()
    if "unsupported url" in lower:
        return UnsupportedPlatformError(
            "This link is not a supported video page or direct video URL.",
            hint="Use a public YouTube, Twitch or Kick video link, or upload the file.",
            details=text[-500:],
        )
    if any(k in lower for k in (
        "private video", "sign in", "login", "members-only", "join this channel", "age-restricted",
        "not available", "unavailable", "removed", "does not exist", "404", "403", "geo", "region",
        "copyright", "subscriber", "this video is only", "no video formats",
    )):
        return SourceAccessError(details=text[-600:])
    if "live" in lower and ("stream" in lower or "event" in lower):
        return SourceAccessError(
            "Live streams that are still running cannot be clipped. Try again after the stream ends.",
            hint="Use a saved VOD link or upload the recorded video.",
            details=text[-500:],
        )
    if any(k in lower for k in ("timed out", "timeout", "connection", "network", "dns", "ssl", "http error", "unable to download")):
        return DownloadError(details=text[-600:])
    return DownloadError(details=text[-600:])


def safe_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
