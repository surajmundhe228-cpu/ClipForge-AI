"""Choose a vertical/landscape layout strategy based on content type and source shape."""
from __future__ import annotations

from backend.core.config import EXPORT_MODES
from video_engine.cropping.focus import two_shot_likely


def _even(value: float, minimum: int = 2) -> int:
    return max(minimum, int(round(value / 2.0)) * 2)


def choose_layout(
    *,
    content_type: str,
    export_mode: str,
    meta: dict,
    clip_start: float,
    clip_end: float,
    visual: dict,
) -> dict:
    src_w = max(2, int(meta.get("width") or 1920))
    src_h = max(2, int(meta.get("height") or 1080))
    aspect = src_w / src_h
    mode = export_mode if export_mode in EXPORT_MODES else "vertical_1080"
    mode_info = EXPORT_MODES[mode]

    if mode == "original_aspect":
        scale = min(1.0, 1920.0 / max(src_w, src_h))
        out_w, out_h = _even(src_w * scale), _even(src_h * scale)
        layout = "plain"
        reason = "Keep the original aspect ratio at the best native quality."
    elif mode == "landscape_1080":
        out_w, out_h = 1920, 1080
        if abs(aspect - 16.0 / 9.0) <= 0.08:
            layout = "fill"
            reason = "Crop slightly to a clean 16:9 landscape frame."
        else:
            layout = "blur_preserve"
            reason = "Keep the whole frame over a blurred 16:9 background to avoid losing content."
    else:
        out_w, out_h = int(mode_info["width"]), int(mode_info["height"])
        target_aspect = out_w / out_h
        if content_type == "gaming" and aspect > 1.08:
            layout = "blur_preserve"
            reason = "Keep the full gameplay view (including HUD and any facecam) over a blurred vertical background."
        elif content_type == "reaction" and aspect > 1.08:
            layout = "blur_preserve"
            reason = "Keep the full reaction frame so both the reaction and its cause stay visible."
        elif content_type in ("podcast", "interview") and aspect > 1.08 and two_shot_likely(visual, clip_start, clip_end):
            layout = "blur_preserve"
            reason = "Two speakers are visible for most of the clip, so the full two-shot is kept over a blurred vertical background."
        elif aspect > 2.05:
            layout = "blur_preserve"
            reason = "The source is ultra-wide, so the full frame is kept over a blurred vertical background."
        else:
            layout = "track"
            if aspect > target_aspect * 1.04:
                reason = "Crop a vertical 9:16 window and follow the main face or subject."
            elif aspect < target_aspect * 0.96:
                reason = "Crop top and bottom to fit 9:16 and follow the main subject."
            else:
                reason = "The source is already close to 9:16; scale it to the vertical canvas."

    orientation = "vertical" if out_h > out_w else ("landscape" if out_w > out_h else "square")
    return {
        "layout": layout,
        "width": out_w,
        "height": out_h,
        "output_aspect": out_w / out_h,
        "source_width": src_w,
        "source_height": src_h,
        "source_aspect": aspect,
        "export_mode": mode,
        "export_label": mode_info["label"],
        "orientation": orientation,
        "reason": reason,
        "needs_focus": layout == "track",
    }
