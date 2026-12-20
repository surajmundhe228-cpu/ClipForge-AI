"""Pydantic request schemas."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class URLJobRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    options: dict[str, Any] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def clean_url(cls, value: str) -> str:
        return value.strip()


class RegenerateRequest(BaseModel):
    options: dict[str, Any] = Field(default_factory=dict)
    exclude_previous: bool = True


class FeedbackRequest(BaseModel):
    action: Literal["keep", "discard", "download", "open"]


class ReexportRequest(BaseModel):
    mode: Literal["vertical_1080", "vertical_720", "original_aspect", "landscape_1080"]


class SettingsUpdate(BaseModel):
    settings: dict[str, Any]


class OpenFolderRequest(BaseModel):
    clip_id: str | None = None
