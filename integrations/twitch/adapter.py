"""Twitch adapter for public VODs and clips."""
from __future__ import annotations

from urllib.parse import urlparse

from backend.core.errors import UnsupportedPlatformError
from integrations.ytdlp_adapter import YtDlpAdapter


class TwitchAdapter(YtDlpAdapter):
    name = "twitch"
    label = "Twitch"
    platform_name = "Twitch"
    hosts = ("twitch.tv", "clips.twitch.tv")

    def can_handle(self, url: str) -> bool:
        if not super().can_handle(url):
            return False
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        parts = [p for p in parsed.path.split("/") if p]
        if host.startswith("clips."):
            return bool(parts)
        if parts[:1] == ["videos"] and len(parts) >= 2:
            return True
        if len(parts) >= 3 and parts[2] == "clip":
            return True
        return False

    def preflight(self, url: str):
        parsed = urlparse(url)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) == 1 and not (parsed.hostname or "").lower().startswith("clips."):
            raise UnsupportedPlatformError(
                "This looks like a live Twitch channel, not a saved video or clip.",
                hint="Use a Twitch VOD link (twitch.tv/videos/...) or a clip link (clips.twitch.tv/...).",
            )
        return super().preflight(url)
