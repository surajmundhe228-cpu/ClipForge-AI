"""Kick adapter for public VODs and clips."""
from __future__ import annotations

from urllib.parse import urlparse

from backend.core.errors import UnsupportedPlatformError
from integrations.ytdlp_adapter import YtDlpAdapter


class KickAdapter(YtDlpAdapter):
    name = "kick"
    label = "Kick"
    platform_name = "Kick"
    hosts = ("kick.com",)

    def can_handle(self, url: str) -> bool:
        if not super().can_handle(url):
            return False
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        parts = [p for p in parsed.path.split("/") if p]
        if host == "kick.com" and ("videos" in parts or "clips" in parts or (parts and parts[0] == "video")):
            return True
        return False

    def preflight(self, url: str):
        parsed = urlparse(url)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) == 1:
            raise UnsupportedPlatformError(
                "This looks like a Kick channel page, not a saved video or clip.",
                hint="Use a Kick VOD link (kick.com/channel/videos/...) or a clip link (kick.com/channel/clips/...).",
            )
        return super().preflight(url)
