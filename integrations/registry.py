"""Pick the right source adapter for a URL."""
from __future__ import annotations

from backend.core.errors import InvalidURLError, UnsupportedPlatformError
from integrations.base import SourceAdapter, validate_http_url
from integrations.direct_upload.adapter import DirectVideoAdapter
from integrations.kick.adapter import KickAdapter
from integrations.twitch.adapter import TwitchAdapter
from integrations.youtube.adapter import YouTubeAdapter

_ADAPTERS: list[SourceAdapter] = [YouTubeAdapter(), TwitchAdapter(), KickAdapter()]
_DIRECT = DirectVideoAdapter()


def detect_adapter(url: str) -> SourceAdapter:
    url = (url or "").strip()
    if not url:
        raise InvalidURLError()
    validate_http_url(url)
    for adapter in _ADAPTERS:
        if adapter.can_handle(url):
            return adapter
    return _DIRECT


def platform_name_for(url: str) -> str:
    try:
        return detect_adapter(url).label
    except Exception:
        return "Direct video URL"
