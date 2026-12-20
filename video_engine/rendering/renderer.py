"""FFmpeg clip renderer: cut, tighten silence, crop/layout, captions, loudness and HD export."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from ai_engine.types import Word
from backend.core.errors import RenderError
from backend.core.stages import STAGE_MAP
from video_engine.cropping.focus import focus_points_for_timeline, refine_focus
from video_engine.cropping.layout import choose_layout
from video_engine.editing.timeline import Timeline, build_timeline, map_words_to_output
from video_engine.ffmpeg_utils import run_ffmpeg, tail_text
from video_engine.ingestion.media_probe import probe_media
from video_engine.subtitles.ass_builder import write_ass
from video_engine.subtitles.styles import resolve_style

PRESETS = {"fast": ("veryfast", 20), "balanced": ("medium", 18), "quality": ("slow", 16)}


def _even(value: float) -> int:
    return max(2, int(round(value / 2.0)) * 2)


def _piecewise_expr(times: list[float], values: list[float], upper: float) -> str:
    """Build a piecewise-linear FFmpeg expression using t (seconds)."""
    if upper <= 0.01:
        return "0"
    if not values:
        return "0"
    if all(abs(v - values[0]) < 0.5 for v in values):
        return f"clip({values[0]:.2f},0,{upper:.2f})"
    last = f"{values[-1]:.2f}"
    for i in range(len(values) - 2, -1, -1):
        t0, t1 = times[i], times[i + 1]
        if t1 - t0 < 0.04:
            continue
        delta = values[i + 1] - values[i]
        if abs(delta) < 0.05:
            segment = f"{values[i]:.2f}"
        else:
            if t0 <= 0.02:
                segment = f"({values[i]:.2f}+({delta:.2f})*t/{t1:.3f})"
            else:
                segment = f"({values[i]:.2f}+({delta:.2f})*(t-{t0:.3f})/{t1 - t0:.3f})"
        last = f"if(lt(t,{t1:.3f}),{segment},{last})"
    if times and times[0] > 0.02:
        last = f"if(lt(t,{times[0]:.3f}),{values[0]:.2f},{last})"
    return f"clip({last},0,{upper:.2f})"


def _base_filter(timeline: Timeline, has_audio: bool) -> tuple[list[str], str, str | None, bool]:
    parts: list[str] = []
    duration = timeline.duration
    if timeline.is_full:
        parts.append(f"[0:v]trim=start=0:end={duration:.3f},setpts=PTS-STARTPTS[basev];")
        if has_audio:
            parts.append(f"[0:a]atrim=start=0:end={duration:.3f},asetpts=PTS-STARTPTS[basea];")
            return parts, "basev", "basea", False
        return parts, "basev", None, True
    inputs = ""
    for i, segment in enumerate(timeline.segments):
        parts.append(f"[0:v]trim=start={segment.src_start:.3f}:end={segment.src_end:.3f},setpts=PTS-STARTPTS[v{i}];")
        if has_audio:
            parts.append(f"[0:a]atrim=start={segment.src_start:.3f}:end={segment.src_end:.3f},asetpts=PTS-STARTPTS[a{i}];")
            inputs += f"[v{i}][a{i}]"
        else:
            inputs += f"[v{i}]"
    count = len(timeline.segments)
    if has_audio:
        parts.append(f"{inputs}concat=n={count}:v=1:a=1[basev][basea];")
        return parts, "basev", "basea", False
    parts.append(f"{inputs}concat=n={count}:v=1:a=0[basev];")
    return parts, "basev", None, True


def _layout_filter(plan: dict, focus_points: list[dict], *, zoom_enabled: bool, timeline_duration: float, fps: float) -> tuple[str, bool]:
    layout = plan["layout"]
    w, h = int(plan["width"]), int(plan["height"])
    src_w, src_h = int(plan["source_width"]), int(plan["source_height"])
    base = "[basev]"
    zoom_used = False

    if layout == "plain":
        return f"{base}scale={w}:{h}:flags=lanczos,setsar=1[vlayout];", False

    if layout == "fill":
        return (
            f"{base}scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:(iw-{w})/2:(ih-{h})/2,"
            f"setsar=1[vlayout];"
        ), False

    if layout == "blur_preserve":
        aspect = src_w / max(1, src_h)
        vertical = plan["orientation"] == "vertical"
        max_fg_h = h * (0.56 if vertical else 0.88)
        center_y = h * (0.395 if vertical else 0.5)
        fg_w = float(w)
        fg_h = fg_w / max(0.1, aspect)
        if fg_h > max_fg_h:
            fg_h = max_fg_h
            fg_w = fg_h * aspect
        if fg_w > w:
            fg_w = float(w)
            fg_h = fg_w / max(0.1, aspect)
        fg_w_i, fg_h_i = _even(fg_w), _even(fg_h)
        x = int((w - fg_w_i) / 2)
        y = int(max(0, min(h - fg_h_i, center_y - fg_h_i / 2)))
        filters = (
            f"{base}split=2[bgsrc][fgsrc];"
            f"[bgsrc]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=30:2,eq=brightness=-0.16:saturation=0.92[bg];"
            f"[fgsrc]scale={fg_w_i}:{fg_h_i}:flags=lanczos[fg];"
            f"[bg][fg]overlay=x={x}:y={y},setsar=1[vlayout];"
        )
        return filters, False

    # Track layout: crop a window around the main subject and follow it over time.
    target_ar = w / h
    crop_w = min(float(src_w), float(src_h) * target_ar)
    crop_h = min(float(src_h), crop_w / target_ar)
    cw = int(crop_w) // 2 * 2
    ch = int(crop_h) // 2 * 2
    cw = max(2, min(src_w, cw))
    ch = max(2, min(src_h, ch))
    max_x = max(0, src_w - cw)
    max_y = max(0, src_h - ch)
    points = focus_points or [{"t": 0.0, "fx": 0.5, "fy": 0.42}]
    points = sorted(points, key=lambda p: p["t"])
    times = [float(p["t"]) for p in points]
    x_values = [max(0.0, min(float(max_x), float(p["fx"]) * src_w - cw / 2.0)) for p in points]
    y_values = [max(0.0, min(float(max_y), float(p["fy"]) * src_h - ch / 2.0)) for p in points] if max_y > 0 else [0.0 for _ in points]
    x_expr = _piecewise_expr(times, x_values, float(max_x))
    y_expr = _piecewise_expr(times, y_values, float(max_y))
    chain = (
        f"{base}crop=w={cw}:h={ch}:x='{x_expr}':y='{y_expr}',scale={w}:{h}:flags=lanczos,setsar=1"
    )
    if zoom_enabled and timeline_duration >= 6.0 and fps > 0:
        total_frames = max(1, int(round(timeline_duration * fps)))
        chain += (
            f",zoompan=z='1+0.03*on/{total_frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d=1:s={w}x{h}:fps={fps:.3f},setsar=1"
        )
        zoom_used = True
    return chain + "[vlayout];", zoom_used


def _build_command(
    *,
    source_path: Path,
    output_path: Path,
    clip_start: float,
    clip_duration: float,
    timeline: Timeline,
    plan: dict,
    focus_points: list[dict],
    has_audio: bool,
    source_fps: float,
    settings: dict,
    zoom_enabled: bool,
    subtitle_file: Path | None,
    quality: str,
) -> tuple[list[str], bool]:
    parts, vbase, abase, silence_input = _base_filter(timeline, has_audio)
    layout_part, zoom_used = _layout_filter(
        plan, focus_points, zoom_enabled=zoom_enabled and bool(settings.get("zoom_effect", True)),
        timeline_duration=timeline.duration, fps=source_fps,
    )
    parts.append(layout_part)
    if subtitle_file is not None:
        parts.append("[vlayout]subtitles=filename=subs.ass,format=yuv420p[vout];")
    else:
        parts.append("[vlayout]format=yuv420p[vout];")

    if has_audio and abase:
        # Always deliver stereo 48 kHz audio; FFmpeg 5.x fails to negotiate a
        # channel layout for mono sources without an explicit stereo format.
        parts.append(
            f"[{abase}]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000:ochl=stereo,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo[aout];"
        )
    elif silence_input:
        parts.append(
            f"[1:a]atrim=duration={timeline.duration:.3f},asetpts=PTS-STARTPTS,aresample=48000:ochl=stereo,"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo[aout];"
        )
    else:
        raise RenderError("Could not build the audio path for this clip.")

    # FFmpeg 5.x rejects a trailing semicolon as an empty filter chain.
    filter_graph = "".join(parts).strip().rstrip(";")
    preset, crf = PRESETS.get(quality, PRESETS["balanced"])
    args: list[str] = []
    thread_limit = os.getenv("CLIPFORGE_FFMPEG_THREADS", "").strip()
    if thread_limit.isdigit() and int(thread_limit) > 0:
        args += ["-filter_complex_threads", thread_limit]
    if clip_start > 0.002:
        args += ["-ss", f"{clip_start:.3f}"]
    args += ["-t", f"{clip_duration + 0.35:.3f}", "-i", str(source_path)]
    if not has_audio:
        args += ["-f", "lavfi", "-t", f"{timeline.duration + 0.5:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    args += [
        "-filter_complex", filter_graph,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-profile:v", "high",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", "-max_muxing_queue_size", "2048",
    ]
    if thread_limit.isdigit() and int(thread_limit) > 0:
        args += ["-threads", thread_limit]
    args.append(str(output_path))
    return args, zoom_used


def render_clip(
    *,
    source_path: str | Path,
    meta: dict,
    clip: dict,
    index: int,
    output_path: str | Path,
    work_dir: str | Path,
    words_all: list[Word] | None,
    audio: dict,
    visual: dict,
    content_type: str,
    settings: dict,
    progress_cb=None,
) -> dict:
    """Render one clip to a high-quality MP4. Raises RenderError on failure."""
    source_path = Path(source_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir)
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    source_duration = float(meta.get("duration") or 0.0)
    clip_start = max(0.0, min(float(clip["start"]), max(0.0, source_duration - 0.5)))
    clip_end = min(source_duration, max(clip_start + 0.5, float(clip["end"])))
    clip_duration = clip_end - clip_start
    if clip_duration < 1.0:
        raise RenderError("The selected clip is too short to render.")
    has_audio = bool(meta.get("has_audio"))
    source_fps = float(meta.get("fps") or 30.0)
    quality = str(settings.get("processing_quality") or "balanced")
    if quality not in PRESETS:
        quality = "balanced"
    language = (settings.get("_language") or "").lower() or None

    words_all = words_all or []
    clip_words = [w for w in words_all if w.end > clip_start + 0.01 and w.start < clip_end - 0.01]
    words_rel = [(max(0.0, w.start - clip_start), min(clip_duration, w.end - clip_start), w.text) for w in clip_words]
    timeline = build_timeline(
        clip_duration,
        words_rel=words_rel,
        remove_silence=bool(settings.get("remove_silence", True)),
        min_gap=float(settings.get("silence_min_gap", 0.9) or 0.9),
    )

    plan = choose_layout(
        content_type=content_type, export_mode=str(settings.get("export_mode") or "vertical_1080"),
        meta=meta, clip_start=clip_start, clip_end=clip_end, visual=visual,
    )

    focus_points: list[dict] = []
    focus_debug: list[dict] = []
    if plan["needs_focus"]:
        points = refine_focus(source_path, clip_start, clip_end, meta, quality=quality)
        focus_debug = points
        focus_points = focus_points_for_timeline(points, timeline)
    else:
        focus_points = [{"t": 0.0, "fx": 0.5, "fy": 0.42}]

    captions_enabled = bool(settings.get("captions_enabled", True))
    mapped_words = map_words_to_output(words_all, clip_start, clip_end, timeline)
    if progress_cb:
        progress_cb(0.15, "Preparing captions and layout" if captions_enabled else "Preparing layout")

    style_id = str(settings.get("subtitle_style") or "bold_creator")
    subtitle_file: Path | None = None
    subtitle_info: dict = {"enabled": captions_enabled, "events": 0}
    if captions_enabled and mapped_words:
        subtitle_file = work_dir / "subs.ass"
        subtitle_info = write_ass(
            subtitle_file, mapped_words, style_id, plan["width"], plan["height"],
            orientation=plan["orientation"], language=language,
        )
        subtitle_info["enabled"] = True
        if not subtitle_info.get("events"):
            subtitle_file = None

    def run_attempt(use_zoom: bool, points: list[dict], reason: str) -> tuple[bool, str]:
        args, zoom_used = _build_command(
            source_path=source_path, output_path=output_path, clip_start=clip_start, clip_duration=clip_duration,
            timeline=timeline, plan=plan, focus_points=points, has_audio=has_audio, source_fps=source_fps,
            settings=settings, zoom_enabled=use_zoom, subtitle_file=subtitle_file, quality=quality,
        )
        if progress_cb:
            progress_cb(0.35, "Rendering video")
        proc = run_ffmpeg(args, cwd=work_dir, timeout=1800)
        if proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 1024:
            return True, ""
        stderr = tail_text(proc.stderr or proc.stdout or "", 1600)
        return False, f"{reason}: {stderr}"

    use_zoom = bool(settings.get("zoom_effect", True)) and plan["layout"] == "track"
    errors: list[str] = []
    ok, err = run_attempt(use_zoom, focus_points, "render")
    if not ok and use_zoom:
        errors.append(err)
        ok, err = run_attempt(False, focus_points, "render without zoom")
    if not ok and plan["layout"] == "track" and len(focus_points) > 1:
        errors.append(err)
        # Last-resort fallback: use a static median focus instead of dynamic tracking.
        xs = sorted(p["fx"] for p in focus_points)
        ys = sorted(p["fy"] for p in focus_points)
        median_point = [{"t": 0.0, "fx": xs[len(xs) // 2], "fy": ys[len(ys) // 2]}]
        ok, err = run_attempt(False, median_point, "render with static focus")
        if ok:
            focus_points = median_point
    if not ok:
        errors.append(err)
        raise RenderError("FFmpeg could not render this clip.", details="\n---\n".join(errors)[-1800:])

    if progress_cb:
        progress_cb(0.92, "Verifying output file")
    try:
        out_info = probe_media(output_path)
    except Exception as exc:  # noqa: BLE001
        raise RenderError("The rendered file could not be verified as a valid MP4.", details=str(exc)) from exc
    if abs(out_info["width"] - plan["width"]) > 2 or abs(out_info["height"] - plan["height"]) > 2:
        raise RenderError(
            "The rendered video has unexpected dimensions.",
            details=f"Expected {plan['width']}x{plan['height']}, got {out_info['width']}x{out_info['height']}.",
        )
    if progress_cb:
        progress_cb(1.0, "Render complete")
    return {
        "file_path": str(output_path),
        "width": out_info["width"],
        "height": out_info["height"],
        "duration": round(out_info["duration"], 3),
        "file_size": output_path.stat().st_size,
        "subtitle_style": style_id,
        "captions_enabled": captions_enabled,
        "export_mode": plan["export_mode"],
        "export_label": plan["export_label"],
        "source_mode": plan["layout"],
        "layout_reason": plan["reason"],
        "timeline": timeline.to_dict(),
        "subtitle_info": subtitle_info,
        "focus": focus_points,
        "source_audio": has_audio,
    }
