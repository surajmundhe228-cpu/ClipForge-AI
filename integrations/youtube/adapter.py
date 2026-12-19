"""YouTube adapter using public yt-dlp extraction (no login, no DRM bypass)."""
from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from integrations.ytdlp_adapter import YtDlpAdapter


class YouTubeAdapter(YtDlpAdapter):
    name = "youtube"
    label = "YouTube"
    platform_name = "YouTube"
    hosts = ("youtube.com", "youtu.be", "youtube-nocookie.com")

    def can_handle(self, url: str) -> bool:
        if not super().can_handle(url):
            return False
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host.endswith("youtu.be"):
            return bool(parsed.path.strip("/"))
        if parsed.path.startswith(("/watch", "/shorts/", "/live/", "/embed/")):
            return True
        # youtube.com/playlist is not a single clip target
        return False

    def preflight(self, url: str):
        parsed = urlparse(url)
        if parsed.path.startswith("/playlist"):
            from backend.core.errors import UnsupportedPlatformError
            raise UnsupportedPlatformError(
                "YouTube playlists are not supported. Paste a single video link.",
                hint="Open the video you want, then copy its /watch, /shorts or youtu.be link.",
            )
        return super().preflight(url)
