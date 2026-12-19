"""Generic public video URL adapter (direct MP4/WebM/etc. or other yt-dlp supported public pages)."""
from __future__ import annotations

from integrations.base import validate_http_url
from integrations.ytdlp_adapter import YtDlpAdapter


class DirectVideoAdapter(YtDlpAdapter):
    name = "direct"
    label = "Direct video URL"
    platform_name = "Direct URL"

    def can_handle(self, url: str) -> bool:
        return True

    def preflight(self, url: str):
        validate_http_url(url)
        return super().preflight(url)

    def download(self, url, workdir, *, progress_cb=None, max_bytes=None):
        validate_http_url(url)
        return super().download(url, workdir, progress_cb=progress_cb, max_bytes=max_bytes)
