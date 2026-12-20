"""End-to-end background processing pipeline for one job."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
import traceback
import uuid
from pathlib import Path

from ai_engine.audio_analysis.analyzer import analyze_audio
from ai_engine.context_analysis.llm import LocalLLM
from ai_engine.moment_detection.content_type import detect_content_type
from ai_engine.moment_detection.viral_engine import ViralMomentEngine
from ai_engine.transcription.segments import build_phrases
from ai_engine.transcription.whisper_transcriber import transcribe_wav
from ai_engine.types import Word
from ai_engine.viral_scoring.scorer import category_label
from backend.core.config import (
    CACHE_DIR, JOBS_DIR, OUTPUT_DIR, TEMP_DIR, UPLOAD_DIR, get_default_settings,
)
from backend.core.errors import (
    ClipForgeError, CorruptedMediaError, DiskSpaceError, FileTooLargeError, InvalidURLError,
    NoInterestingMomentsError, RenderError, SourceAccessError, UnsupportedFileError,
    UnsupportedPlatformError, DownloadError, TranscriptionError, ModelUnavailableError, JobCancelled,
)
from backend.core.stages import STAGE_KEYS
from backend.database import repository as repo
from backend.database.db import utc_now
from integrations.registry import detect_adapter
from video_engine.ffmpeg_utils import run_ffmpeg, tail_text
from video_engine.ingestion.media_probe import media_summary, probe_media
from video_engine.rendering.renderer import render_clip

logger = logging.getLogger("clipforge.pipeline")

MIN_FREE_BYTES = 900 * 1024 * 1024


def _cache_path(job_id: str, name: str) -> Path:
    directory = JOBS_DIR / job_id / "cache"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{name}.json"


def _read_cache(job_id: str, name: str, key: str) -> dict | None:
    path = _cache_path(job_id, name)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("key") == key and isinstance(data.get("value"), dict):
            return data["value"]
    except (OSError, ValueError, TypeError):
        return None
    return None


def _write_cache(job_id: str, name: str, key: str, value: dict) -> None:
    path = _cache_path(job_id, name)
    temp = path.with_suffix(".tmp")
    try:
        temp.write_text(json.dumps({"key": key, "value": value}, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _file_signature(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def _safe_slug(text: str, fallback: str = "clip") -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", text or "").strip("_")
    slug = re.sub(r"_+", "_", slug)
    return (slug[:48] or fallback).strip("_") or fallback


def _find_url_source(work_dir: Path) -> Path | None:
    source_dir = work_dir / "source"
    if not source_dir.exists():
        return None
    candidates = [
        p for p in source_dir.glob("source.*")
        if p.is_file() and p.suffix.lower() not in (".part", ".ytdl", ".json") and p.stat().st_size > 1024
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_size, reverse=True)
    return candidates[0]


def _empty_audio_analysis(duration: float) -> dict:
    step = 0.5
    n_bins = max(1, int((duration + step - 1) // step))
    zeros = [0.0] * n_bins
    return {
        "step": step, "duration": round(duration, 3), "bins": n_bins, "energy": zeros, "peak_db": [-90.0] * n_bins,
        "reaction": zeros, "flux": zeros, "onset": zeros, "speech": zeros, "vad_segments": [], "speech_ratio": 0.0,
        "audio_peaks": [], "classifier": {"status": "disabled", "events": [], "model": None}, "vad_fallback": False,
        "warnings": ["No audio track: audio analysis was skipped and visual signals are used."],
        "stats": {"loudness_p10_db": -90.0, "loudness_p95_db": -90.0, "noise_floor_db": -90.0},
    }


def _empty_visual_analysis(duration: float, warning: str) -> dict:
    return {
        "step": 1.0, "duration": round(duration, 3), "frames": [], "scene_cuts": [], "scene_backend": "unavailable",
        "visual_peaks": [], "scanned_frames": 0, "face_backend": "unavailable", "warnings": [warning],
        "summary": {"avg_motion": 0.0, "scene_cut_count": 0, "face_frame_ratio": 0.0, "avg_face_count": 0.0, "sharpness": 0.0},
    }


def _check_disk(required_free: int, message: str) -> None:
    free = shutil.disk_usage(TEMP_DIR).free
    if free < required_free:
        raise DiskSpaceError(
            message,
            hint=f"Free at least {required_free / (1024 ** 3):.1f} GB on the drive that holds ClipForge AI.",
            details=f"Available: {free / (1024 ** 3):.2f} GB",
        )


def run_pipeline(job_id: str) -> None:
    """Run the full analysis and rendering pipeline. All failures are stored on the job."""
    job = repo.get_job(job_id, include_clips=False)
    if not job:
        logger.error("Job %s not found", job_id)
        return
    if job.get("status") == "cancelled":
        logger.info("Job %s is already cancelled", job_id)
        return
    started_at = time.time()
    options = {**get_default_settings(), **(job.get("options") or {})}
    timings: dict[str, float] = {}
    stage_started: dict[str, float] = {}

    work_dir = JOBS_DIR / job_id
    work_dir.mkdir(parents=True, exist_ok=True)
    output_dir = OUTPUT_DIR / job_id
    metadata = dict(job.get("metadata") or {})
    source_title = job.get("source_title") or ""
    extra_warnings: list[str] = []

    def enter(stage: str, progress: float = 0.0, message: str = "") -> None:
        now = time.time()
        if stage not in stage_started:
            stage_started[stage] = now
            timings[stage] = 0.0
        repo.update_job_stage(job_id, stage, progress, message)

    def current_elapsed(stage: str) -> float:
        return time.time() - stage_started.get(stage, time.time())

    try:
        # ------------------------------------------------------------------
        # 1. LOADING
        # ------------------------------------------------------------------
        enter("loading", 0.01, "Preparing workspace")
        _check_disk(MIN_FREE_BYTES, "Not enough free disk space to start processing.")
        source_path: Path | None = None
        source_info_dict: dict = {}
        metadata["job_started_at"] = utc_now()

        if job["source_type"] == "upload":
            metadata_path = metadata.get("source_path")
            if metadata_path and Path(metadata_path).exists():
                source_path = Path(metadata_path)
            else:
                matches = [p for p in UPLOAD_DIR.glob(f"{job_id}.*") if p.is_file()]
                source_path = matches[0] if matches else None
            if source_path is None or not source_path.exists() or source_path.stat().st_size == 0:
                raise CorruptedMediaError(
                    "The uploaded video file could not be found. Upload it again.",
                    hint="The temp upload may have been removed. Go back and upload the file once more.",
                )
            max_bytes = int(float(options.get("max_video_gb", 8.0)) * 1024 ** 3)
            if source_path.stat().st_size > max_bytes:
                raise FileTooLargeError(
                    f"The uploaded video is larger than the {options.get('max_video_gb', 8.0)} GB limit.",
                    hint="Raise the limit in Settings, or trim/compress the video before uploading.",
                )
            metadata["source_path"] = str(source_path)
        else:
            url = str(job.get("source_value") or "").strip()
            if not url:
                raise InvalidURLError()
            reusable = _find_url_source(work_dir) if job.get("revision", 0) > 0 or metadata.get("source_url") == url else None
            if reusable is not None:
                source_path = reusable
                source_info_dict = metadata.get("source_info") or {}
                enter("loading", 0.35, "Reusing the previously downloaded source for this job")
            else:
                adapter = detect_adapter(url)
                enter("loading", 0.04, f"Checking {adapter.label} link")
                info = adapter.preflight(url)
                source_title = info.title or source_title
                repo.update_job(job_id, {"source_title": source_title})
                enter("loading", 0.10, "Downloading video (public access only)")
                source_dir = work_dir / "source"
                max_bytes = int(float(options.get("max_video_gb", 8.0)) * 1024 ** 3)
                _check_disk(MIN_FREE_BYTES, "Not enough free disk space to download this video.")

                def download_progress(fraction: float, message: str) -> None:
                    enter("loading", 0.10 + 0.82 * max(0.0, min(1.0, fraction)), message)

                source_path, info = adapter.download(url, source_dir, progress_cb=download_progress, max_bytes=max_bytes)
                source_title = info.title or source_title
                source_info_dict = {
                    "platform": info.platform, "title": info.title, "uploader": info.uploader,
                    "duration": info.duration, "webpage_url": info.webpage_url, "extractor": info.extractor,
                }
                metadata["source_url"] = url
                metadata["source_info"] = source_info_dict
                repo.update_job(job_id, {"source_title": source_title, "metadata_json": metadata})

        if source_path is None or not source_path.exists():
            raise DownloadError("The video source is missing after loading.")

        _check_disk(max(MIN_FREE_BYTES, int(source_path.stat().st_size * 1.1) + 512 * 1024 * 1024), "Not enough free disk space to analyze and render this video.")
        enter("loading", 0.86, "Reading video metadata")
        # Backend storage is separate from the source for URL jobs; uploads stay in storage/uploads.
        meta = probe_media(source_path)
        title_guess = source_title or metadata.get("source_info", {}).get("title") or Path(job.get("original_filename") or source_path.name).stem
        meta["source_title"] = title_guess or "Untitled video"
        metadata["media"] = media_summary(meta)
        metadata["source_title"] = meta["source_title"]
        metadata["source_file_size"] = source_path.stat().st_size
        repo.update_job(job_id, {"metadata_json": metadata, "source_title": meta["source_title"]})
        timings["loading"] = round(current_elapsed("loading"), 2)
        enter("loading", 1.0, f"Loaded {meta['width']}x{meta['height']} video, {meta['duration'] / 60:.1f} min")
        duration = float(meta["duration"])
        source_sig = _file_signature(source_path)

        # Raw analysis caches
        cache_dir = work_dir / "cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        wav_path = cache_dir / "audio_16k.wav"

        # ------------------------------------------------------------------
        # 2. EXTRACT AUDIO
        # ------------------------------------------------------------------
        if not meta.get("has_audio"):
            repo.mark_job_skipped(job_id, "extracting_audio", "No audio track found; continuing with visual analysis")
            timings["extracting_audio"] = 0.0
            audio_result: dict | None = None
        else:
            enter("extracting_audio", 0.05, "Extracting audio track")
            needs_extract = not wav_path.exists() or wav_path.stat().st_size <= 44
            if not needs_extract:
                wav_sig = _file_signature(wav_path)
                if metadata.get("wav_source_sig") != source_sig:
                    needs_extract = True
            if needs_extract:
                proc = run_ffmpeg([
                    "-i", str(source_path), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_path),
                ], timeout=1200)
                if proc.returncode != 0 or not wav_path.exists() or wav_path.stat().st_size <= 44:
                    stderr = tail_text(proc.stderr or "", 1200)
                    raise CorruptedMediaError(
                        "The audio track could not be decoded.",
                        hint="Try converting the video to MP4 (H.264 + AAC) and upload it again.",
                        details=stderr,
                    )
                metadata["wav_source_sig"] = source_sig
                repo.update_job(job_id, {"metadata_json": metadata})
            timings["extracting_audio"] = round(current_elapsed("extracting_audio"), 2)
            enter("extracting_audio", 1.0, "Audio extracted (16 kHz mono)")
            audio_result = None

        # ------------------------------------------------------------------
        # 3. TRANSCRIBE
        # ------------------------------------------------------------------
        words: list[Word] = []
        phrases = []
        transcript_result: dict = {}
        language: str | None = None
        if not meta.get("has_audio"):
            repo.mark_job_skipped(job_id, "transcribing", "No audio track; speech transcription skipped")
            timings["transcribing"] = 0.0
        else:
            model_name = str(options.get("whisper_model") or "base")
            requested_language = str(options.get("whisper_language") or "auto")
            quality = str(options.get("processing_quality") or "balanced")
            wav_sig = _file_signature(wav_path)
            key = f"{model_name}|{requested_language}|{quality}|{wav_sig}"
            started = time.time()
            stage_started["transcribing"] = started
            timings["transcribing"] = 0.0
            cached = _read_cache(job_id, "transcript", key)
            if cached is not None:
                transcript_result = cached
                enter("transcribing", 1.0, "Loaded cached transcript")
            else:
                enter("transcribing", 0.01, "Loading speech model (first run may download it once)")
                try:
                    transcript_result = transcribe_wav(
                        wav_path, model_name=model_name, language=requested_language,
                        requested_device=str(options.get("compute_device") or "auto"), quality=quality,
                        progress_cb=lambda fraction, message: enter("transcribing", 0.02 + 0.97 * max(0.0, min(1.0, fraction)), message),
                    )
                except (ModelUnavailableError, TranscriptionError):
                    raise
                except Exception as exc:  # noqa: BLE001
                    raise TranscriptionError("Speech transcription failed unexpectedly.", details=str(exc)) from exc
                _write_cache(job_id, "transcript", key, transcript_result)
                enter("transcribing", 1.0, f"Transcribed {len(transcript_result.get('words', []))} words")
            timings["transcribing"] = round(current_elapsed("transcribing"), 2)
            language = transcript_result.get("language") if transcript_result.get("language") not in (None, "", "unknown") else None
            words = [Word.from_dict(w) for w in transcript_result.get("words", [])]
            phrases = build_phrases(words, language=language)
            if not transcript_result.get("has_speech"):
                enter("transcribing", 1.0, "No clear speech found; using audio and visual signals")
            for warning in transcript_result.get("warnings", []) or []:
                if warning not in extra_warnings:
                    extra_warnings.append(warning)

        # ------------------------------------------------------------------
        # 4. ANALYZE CONTENT
        # ------------------------------------------------------------------
        quality = str(options.get("processing_quality") or "balanced")
        started = time.time()
        stage_started["analyzing_content"] = started
        timings["analyzing_content"] = 0.0
        enter("analyzing_content", 0.02, "Analyzing audio events")

        audio_key = "|".join([
            quality, str(bool(options.get("audio_classifier_enabled"))), str(options.get("audio_classifier_model") or ""),
            str(language or "auto"), str(len(words)), wav_path.exists() and _file_signature(wav_path) or "none",
        ])
        if not meta.get("has_audio"):
            audio_analysis = _empty_audio_analysis(duration)
        else:
            cached = _read_cache(job_id, "audio", audio_key)
            if cached is not None:
                audio_analysis = cached
                enter("analyzing_content", 0.42, "Loaded cached audio analysis")
            else:
                try:
                    audio_analysis = analyze_audio(
                        wav_path, duration=duration, words=words, quality=quality,
                        audio_classifier_enabled=bool(options.get("audio_classifier_enabled")),
                        audio_classifier_model=str(options.get("audio_classifier_model") or "MIT/ast-finetuned-audioset-10-10-0.4593"),
                    )
                except Exception as exc:  # noqa: BLE001
                    extra_warnings.append(f"Audio analysis had a problem ({type(exc).__name__}); speech and visual signals are still used.")
                    logger.exception("Audio analysis failed for job %s", job_id)
                    audio_analysis = _empty_audio_analysis(duration)
                _write_cache(job_id, "audio", audio_key, audio_analysis)
                enter("analyzing_content", 0.42, f"Audio analyzed: speech {audio_analysis.get('speech_ratio', 0) * 100:.0f}% of the video")
        for warning in audio_analysis.get("warnings", []) or []:
            if warning not in extra_warnings:
                extra_warnings.append(warning)

        enter("analyzing_content", 0.45, "Scanning visuals, faces and scene changes")
        visual_key = f"{quality}|{source_sig}"
        cached_visual = _read_cache(job_id, "visual", visual_key)
        if cached_visual is not None:
            visual_analysis = cached_visual
            enter("analyzing_content", 0.92, "Loaded cached visual analysis")
        else:
            try:
                from ai_engine.visual_analysis.analyzer import analyze_visual

                visual_analysis = analyze_visual(
                    source_path, duration=duration, fps_hint=float(meta.get("fps") or 30.0), quality=quality,
                    progress_cb=lambda fraction, message: enter("analyzing_content", 0.45 + 0.47 * max(0.0, min(1.0, fraction)), message),
                    cancel_check=lambda: (repo.get_job(job_id, include_clips=False) or {}).get("status") == "cancelled",
                    timeout_seconds=1200.0,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Visual analysis failed for job %s", job_id)
                visual_analysis = _empty_visual_analysis(duration, f"Visual analysis failed ({type(exc).__name__}); audio and speech signals are still used.")
            _write_cache(job_id, "visual", visual_key, visual_analysis)
            enter("analyzing_content", 0.92, f"Visual scan complete: {visual_analysis.get('scanned_frames', 0)} frames checked")
        for warning in visual_analysis.get("warnings", []) or []:
            if warning not in extra_warnings:
                extra_warnings.append(warning)

        content_type_result = detect_content_type(
            transcript_result.get("text", ""), audio_analysis, visual_analysis, duration=duration, source_title=meta.get("source_title", ""),
        )
        content_type = content_type_result["type"]
        repo.update_job(job_id, {
            "content_type": content_type, "content_type_label": content_type_result["label"],
            "content_type_confidence": content_type_result["confidence"],
        })
        timings["analyzing_content"] = round(current_elapsed("analyzing_content"), 2)
        enter(
            "analyzing_content", 1.0,
            f"Detected format: {content_type_result['label']} ({content_type_result['confidence'] * 100:.0f}% confidence)",
        )

        # ------------------------------------------------------------------
        # 5. FIND INTERESTING MOMENTS
        # ------------------------------------------------------------------
        started = time.time()
        stage_started["finding_moments"] = started
        timings["finding_moments"] = 0.0
        enter("finding_moments", 0.02, "Generating candidate moments across the whole video")
        llm = LocalLLM(options)
        feedback_profile = repo.get_feedback_profile() if options.get("use_feedback", True) else {}
        engine = ViralMomentEngine(options, feedback_profile=feedback_profile, llm=llm)
        result = engine.find(
            phrases=phrases, audio=audio_analysis, visual=visual_analysis, meta=meta, content_type=content_type,
            duration=duration, avoid_ranges=job.get("avoid_ranges") or [],
            content_type_label=content_type_result["label"],
            progress_cb=lambda fraction, message: enter("finding_moments", 0.02 + 0.97 * max(0.0, min(1.0, fraction)), message),
        )
        diagnostics = result.get("diagnostics") or {}
        selected = result["selected"]
        for warning in diagnostics.get("warnings", []) or []:
            if warning and warning not in extra_warnings:
                extra_warnings.append(warning)
        timings["finding_moments"] = round(current_elapsed("finding_moments"), 2)
        if not selected:
            top = float(diagnostics.get("top_score") or 0.0)
            threshold = float(diagnostics.get("threshold") or options.get("min_viral_score") or 42.0)
            raise NoInterestingMomentsError(
                f"No moment passed the minimum score of {threshold:.0f} (best candidate scored {top:.1f}).",
            )
        enter(
            "finding_moments", 1.0,
            f"Found {len(selected)} strong moment{'s' if len(selected) != 1 else ''} from {diagnostics.get('generated_candidates', 0)} candidates",
        )

        # ------------------------------------------------------------------
        # 6. RANK CLIPS
        # ------------------------------------------------------------------
        started = time.time()
        stage_started["ranking_clips"] = started
        enter("ranking_clips", 0.35, "Removing duplicate and overlapping moments")
        enter("ranking_clips", 0.75, "Applying viral-potential weights and feedback")
        timings["ranking_clips"] = round(time.time() - started, 2)
        weights_txt = ", ".join(f"{k} {float(v):.0f}%" for k, v in (selected[0].breakdown.get("weights") or {}).items())
        enter("ranking_clips", 1.0, f"Top {len(selected)} selected (threshold {engine.min_score:.0f}/100, weights: {weights_txt})")

        # ------------------------------------------------------------------
        # 7-9. EDIT, CAPTION, RENDER
        # ------------------------------------------------------------------
        output_dir.mkdir(parents=True, exist_ok=True)
        # Remove stale outputs from earlier attempts of this job.
        for old in output_dir.glob("*.mp4"):
            try:
                old.unlink()
            except OSError:
                pass
        render_options = dict(options)
        render_options["_language"] = language or ""
        total = len(selected)
        rendered: list[tuple] = []
        render_failures: list[dict] = []
        timings["editing_videos"] = 0.0
        timings["adding_captions"] = 0.0
        timings["rendering"] = 0.0
        phase_starts: dict[str, float] = {}

        def set_render_progress(overall_fraction: float, message: str) -> None:
            overall_fraction = max(0.0, min(1.0, overall_fraction))
            if overall_fraction < 0.25:
                enter("editing_videos", overall_fraction / 0.25, message)
            elif overall_fraction < 0.45:
                enter("adding_captions", (overall_fraction - 0.25) / 0.20, message)
            else:
                enter("rendering", (overall_fraction - 0.45) / 0.55, message)

        enter("editing_videos", 0.0, "Planning cuts, framing and captions")
        for i, candidate in enumerate(selected):
            base_fraction = i / total
            set_render_progress(max(0.001, base_fraction + 0.002), f"Preparing clip {i + 1} of {total}: {candidate.title[:44] or 'clip'}")

            def clip_progress(sub_fraction: float, message: str, _i: int = i) -> None:
                # Map renderer sub-steps into the three output phases.
                if sub_fraction < 0.15:
                    sub = 0.12
                elif sub_fraction < 0.35:
                    sub = 0.25
                elif sub_fraction < 0.92:
                    sub = 0.60
                else:
                    sub = 1.0
                overall = (_i + sub) / total
                label = f"Clip {_i + 1}/{total}: {message}"
                set_render_progress(overall, label)

            filename = f"{i + 1:02d}_{_safe_slug(candidate.title)}_{candidate.category}.mp4"
            final_path = output_dir / filename
            render_dir = TEMP_DIR / "jobs" / job_id / f"clip_{i + 1:02d}_{uuid.uuid4().hex[:6]}"
            try:
                render_started = time.time()
                render_result = render_clip(
                    source_path=source_path, meta=meta, clip=candidate.to_dict(), index=i, output_path=final_path,
                    work_dir=render_dir, words_all=words, audio=audio_analysis, visual=visual_analysis,
                    content_type=content_type, settings=render_options, progress_cb=clip_progress,
                )
                render_result["render_seconds"] = round(time.time() - render_started, 2)
                rendered.append((candidate, render_result))
                set_render_progress((i + 1) / total, f"Clip {i + 1} of {total} rendered at {render_result['width']}x{render_result['height']}")
            except RenderError as exc:
                logger.exception("Render failed for clip %s of job %s", i + 1, job_id)
                logger.error("Render error details for clip %s: %s", i + 1, exc.details)
                render_failures.append({"clip_index": i + 1, "title": candidate.title, "message": exc.message, "details": exc.details})
                try:
                    final_path.unlink(missing_ok=True)
                except OSError:
                    pass
            finally:
                if not options.get("keep_temp"):
                    shutil.rmtree(render_dir, ignore_errors=True)
        if not rendered:
            first = render_failures[0] if render_failures else {}
            raise RenderError(
                "None of the selected clips could be rendered.",
                details=(first.get("details") or first.get("message") or "Unknown FFmpeg error.")[:1500],
            )
        for failure in render_failures:
            extra_warnings.append(f"Clip {failure['clip_index']} could not be rendered and was skipped: {failure['message']}")
        enter("rendering", 1.0, f"Rendered {len(rendered)} of {len(selected)} clips")
        timings["editing_videos"] = round(timings.get("editing_videos", 0.0) + 0.0, 2)

        # Persist clips in rank order.
        created_clips: list[dict] = []
        for idx, (candidate, render_result) in enumerate(rendered):
            clip_id = uuid.uuid4().hex[:16]
            clip_record = {
                "id": clip_id, "job_id": job_id, "idx": idx, "title": candidate.title,
                "description": candidate.description, "hashtags_json": candidate.hashtags, "caption": candidate.caption,
                "category": candidate.category, "category_label": category_label(candidate.category), "reason": candidate.reason,
                "transcript": candidate.transcript, "start_time": round(candidate.start, 3), "end_time": round(candidate.end, 3),
                "duration": round(float(render_result["duration"]), 3), "score": candidate.score,
                "score_breakdown_json": candidate.breakdown, "file_path": render_result["file_path"],
                "file_size": int(render_result["file_size"]), "width": int(render_result["width"]), "height": int(render_result["height"]),
                "subtitle_style": render_result["subtitle_style"], "export_mode": render_result["export_mode"],
                "export_label": render_result["export_label"], "source_mode": render_result["source_mode"],
                "created_at": utc_now(),
            }
            created_clips.append(repo.add_clip(clip_record))

        total_elapsed = round(time.time() - started_at, 2)
        summary = {
            "generated_at": utc_now(),
            "total_seconds": total_elapsed,
            "timings": timings,
            "notes": [
                "Viral potential scores are heuristic rankings from 0 to 100 and do not guarantee virality.",
                "All analysis and rendering ran locally on this computer.",
            ],
            "warnings": extra_warnings,
            "content_type": content_type_result,
            "transcription": {
                "language": transcript_result.get("language"), "language_probability": transcript_result.get("language_probability"),
                "model": transcript_result.get("model"), "device": transcript_result.get("device"),
                "word_count": len(transcript_result.get("words", [])), "has_speech": transcript_result.get("has_speech", False),
                "elapsed_seconds": transcript_result.get("elapsed_seconds"), "cached": False,
            },
            "audio": {
                "speech_ratio": audio_analysis.get("speech_ratio"), "vad_segments": len(audio_analysis.get("vad_segments") or []),
                "classifier": (audio_analysis.get("classifier") or {}).get("status"), "vad_fallback": audio_analysis.get("vad_fallback"),
                "stats": audio_analysis.get("stats"),
            },
            "visual": {
                "scanned_frames": visual_analysis.get("scanned_frames"), "face_backend": visual_analysis.get("face_backend"),
                "scene_backend": visual_analysis.get("scene_backend"), "scene_cut_count": (visual_analysis.get("summary") or {}).get("scene_cut_count"),
                "face_frame_ratio": (visual_analysis.get("summary") or {}).get("face_frame_ratio"),
            },
            "llm": {
                "enabled": bool(options.get("llm_enabled", True)), "available": llm.status().get("available"),
                "model": llm.status().get("model"), "reviewed_candidates": diagnostics.get("llm_reviewed", 0),
                "note": llm.status().get("error") if not llm.status().get("available") else "Local LLM reviewed top candidates and wrote clip metadata.",
            },
            "moment_engine": {
                k: v for k, v in diagnostics.items() if k not in ("warnings",)
            },
            "media": media_summary(meta),
            "output_dir": str(output_dir),
            "render_failures": render_failures,
            "clips": [
                {
                    "idx": idx, "score": candidate.score, "category": candidate.category,
                    "layout": render_result["source_mode"], "layout_reason": render_result["layout_reason"],
                    "timeline": render_result["timeline"], "subtitles": render_result["subtitle_info"],
                }
                for idx, (candidate, render_result) in enumerate(rendered)
            ],
        }
        repo.update_job(job_id, {"summary_json": summary, "metadata_json": metadata})
        repo.mark_job_completed(job_id, summary)
        logger.info("Job %s completed in %.1fs with %d clips", job_id, total_elapsed, len(created_clips))
    except JobCancelled:
        logger.info("Job %s was cancelled by the user", job_id)
        repo.mark_job_cancelled(job_id)
    except ClipForgeError as exc:
        logger.warning("Job %s failed: %s - %s", job_id, exc.code, exc.message)
        repo.mark_job_failed(job_id, exc.to_dict())
    except Exception as exc:  # noqa: BLE001
        tb = traceback.format_exc()
        logger.error("Job %s crashed: %s\n%s", job_id, exc, tb)
        repo.mark_job_failed(job_id, {
            "code": "INTERNAL_ERROR", "title": "Unexpected processing error",
            "message": "ClipForge AI stopped because of an unexpected error.",
            "hint": "Check the backend terminal for details, then click Regenerate clips or try another video.",
            "details": f"{type(exc).__name__}: {exc}\n{tb[-900:]}",
        })
