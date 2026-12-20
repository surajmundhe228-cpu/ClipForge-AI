"""Error types with user-facing messages."""
from __future__ import annotations


class ClipForgeError(Exception):
    code = "INTERNAL_ERROR"
    title = "Something went wrong"

    def __init__(self, message: str, *, hint: str | None = None, details: str | None = None):
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.details = details

    def to_dict(self) -> dict:
        data = {"code": self.code, "title": self.title, "message": self.message}
        if self.hint:
            data["hint"] = self.hint
        if self.details:
            # FFmpeg and model errors put the useful line at the end.
            data["details"] = self.details[-1800:]
        return data


class InvalidURLError(ClipForgeError):
    code = "INVALID_URL"
    title = "Invalid video URL"
    def __init__(self, message="Enter a full public http:// or https:// video URL.", **kw):
        super().__init__(message, hint="Paste a YouTube, Twitch, Kick or direct video link, or upload a file instead.", **kw)


class UnsupportedPlatformError(ClipForgeError):
    code = "UNSUPPORTED_PLATFORM"
    title = "Unsupported platform"


class SourceAccessError(ClipForgeError):
    code = "SOURCE_UNAVAILABLE"
    title = "Video cannot be accessed"
    def __init__(self, message="This video is private, removed, region-locked or otherwise unavailable.", **kw):
        kw.setdefault("hint", "Only public videos can be downloaded. Upload the video file instead.")
        super().__init__(message, **kw)


class DownloadError(ClipForgeError):
    code = "DOWNLOAD_FAILED"
    title = "Download failed"
    def __init__(self, message="The video could not be downloaded from this URL.", **kw):
        kw.setdefault("hint", "Check the link and your internet connection, or upload the video file instead.")
        super().__init__(message, **kw)


class UnsupportedFileError(ClipForgeError):
    code = "UNSUPPORTED_FORMAT"
    title = "Unsupported file"


class FileTooLargeError(ClipForgeError):
    code = "FILE_TOO_LARGE"
    title = "Video is too large"


class CorruptedMediaError(ClipForgeError):
    code = "CORRUPTED_MEDIA"
    title = "Video file cannot be read"


class MissingAudioError(ClipForgeError):
    code = "MISSING_AUDIO"
    title = "No audio track"


class TranscriptionError(ClipForgeError):
    code = "TRANSCRIPTION_FAILED"
    title = "Transcription failed"


class ModelUnavailableError(ClipForgeError):
    code = "MODEL_UNAVAILABLE"
    title = "AI model unavailable"
    def __init__(self, message="The speech model could not be loaded.", **kw):
        kw.setdefault("hint", "The first run downloads a free Whisper model from Hugging Face. Check your internet connection and try again.")
        super().__init__(message, **kw)


class NoInterestingMomentsError(ClipForgeError):
    code = "INSUFFICIENT_MOMENTS"
    title = "No strong moments found"
    def __init__(self, message="The analysis did not find enough engaging moments above your score threshold.", **kw):
        kw.setdefault("hint", "Lower the minimum score or minimum duration in Settings, or try a video with more speech or action.")
        super().__init__(message, **kw)


class RenderError(ClipForgeError):
    code = "RENDER_FAILED"
    title = "Video rendering failed"


class DiskSpaceError(ClipForgeError):
    code = "INSUFFICIENT_DISK_SPACE"
    title = "Not enough disk space"


class FFmpegMissingError(ClipForgeError):
    code = "FFMPEG_MISSING"
    title = "FFmpeg is not available"
    def __init__(self, message="FFmpeg or FFprobe could not be found.", **kw):
        kw.setdefault("hint", "Run START_CLIPFORGE.bat again or install FFmpeg and add it to PATH.")
        super().__init__(message, **kw)


class JobCancelled(Exception):
    pass
