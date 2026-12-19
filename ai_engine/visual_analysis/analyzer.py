"""Efficient visual analysis with sampled frames, scene cuts, motion and faces.

The scan is intentionally sequential and sample-based. PySceneDetect is not used here
because decoding a long video in one pass dominated processing time for 15+ minute
videos. OpenCV seeks cheaply to the frames that are actually analyzed, and only a
small number of additional frames are decoded around detected scene changes.
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ai_engine.visual_analysis.face_detector import FaceDetector, face_histogram

SCAN_WIDTH = {"fast": 288, "balanced": 352, "quality": 448}
FACE_SCAN_WIDTH = 224
SAMPLE_STEP = {"fast": 1.5, "balanced": 1.0, "quality": 0.6}
DENSE_STEP = {"fast": 0.5, "balanced": 0.25, "quality": 0.2}
DENSE_WINDOW_SECONDS = 2.0
DUPLICATE_MOTION_THRESHOLD = 0.006


def detect_scene_cuts(video_path: str | Path, fps: float, duration: float) -> tuple[list[float], str, str | None]:
    """Compatibility helper. Scene cuts are now estimated from sampled frames."""
    return [], "sampled-frame-difference", None


def _peak_list(times: np.ndarray, values: np.ndarray, cutoff: float, min_sep: float, limit: int = 36) -> list[dict]:
    order = np.argsort(values)[::-1]
    selected: list[int] = []
    for idx in order:
        if len(selected) >= limit or float(values[idx]) < cutoff:
            break
        if all(abs(float(times[idx]) - float(times[other])) >= min_sep for other in selected):
            selected.append(int(idx))
    selected.sort()
    return [{"time": round(float(times[i]), 2), "value": round(float(values[i]), 3)} for i in selected]


def analyze_visual(
    video_path: str | Path,
    *,
    duration: float,
    fps_hint: float = 30.0,
    quality: str = "balanced",
    progress_cb: Callable[[float, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
    timeout_seconds: float | None = None,
) -> dict:
    quality = quality if quality in SAMPLE_STEP else "balanced"
    duration = max(0.5, float(duration))
    base_step = SAMPLE_STEP[quality]
    # Keep long videos bounded without making short videos too sparse.
    if duration < 75:
        base_step = min(base_step, max(0.25, duration / 90.0))
    base_step = max(0.25, base_step)
    dense_step = DENSE_STEP[quality]
    warnings: list[str] = []

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {
            "step": base_step, "duration": round(duration, 3), "frames": [], "scene_cuts": [], "scene_backend": "unavailable",
            "visual_peaks": [], "scanned_frames": 0, "face_backend": "unavailable",
            "warnings": ["OpenCV could not open this video; visual analysis was skipped."],
            "summary": {"avg_motion": 0.0, "scene_cut_count": 0, "face_frame_ratio": 0.0, "avg_face_count": 0.0, "sharpness": 0.0},
        }

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or float(fps_hint or 30.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if frame_count > 0 and fps > 0:
        duration = min(duration, frame_count / fps + 0.25)
    dense_frame_interval = max(1, int(round(fps * dense_step)))
    dense_phase = 0

    detector = FaceDetector()
    frames: list[dict] = []
    scene_cuts: list[float] = []
    prev_gray: np.ndarray | None = None
    prev_hist: np.ndarray | None = None
    prev_faces: list[dict] = []
    prev_time = 0.0
    last_cut_time = -10.0
    dense_until = -1.0
    last_dense_trigger = -100.0
    dense_frames = 0
    MAX_DENSE_FRAMES = 240
    next_base_time = 0.0
    scanned = 0
    start_time = time.time()
    frame_idx = 0
    progress_counter = 0

    while True:
        if cancel_check is not None and cancel_check():
            cap.release()
            raise RuntimeError("visual analysis cancelled")
        if timeout_seconds is not None and time.time() - start_time > timeout_seconds:
            warnings.append("Visual analysis stopped at the configured time limit; partial visual data is used.")
            break
        if frame_count > 0 and frame_idx >= frame_count:
            break
        if frame_count <= 0 and frame_idx > int(duration * fps) + 5:
            break

        current_time = frame_idx / fps if fps > 0 else float(frame_idx)
        is_dense = dense_until > current_time
        is_dense_sample = is_dense and (frame_idx % dense_frame_interval == dense_phase)
        is_base = (not is_dense) and current_time + 1e-9 >= next_base_time

        if not (is_base or is_dense_sample):
            if not cap.grab():
                break
            frame_idx += 1
            continue

        ok, frame = cap.read()
        if not ok or frame is None or frame.size == 0:
            break

        fh, fw = frame.shape[:2]
        scale = min(1.0, SCAN_WIDTH[quality] / float(max(1, fw)))
        small_w, small_h = max(32, int(fw * scale)), max(32, int(fh * scale))
        small = cv2.resize(frame, (small_w, small_h), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        lap_var = float(cv2.Laplacian(gray, cv2.CV_32F).var())
        sharpness = float(min(1.0, max(0.0, lap_var / 650.0)))

        raw_motion = 0.0
        if prev_gray is not None:
            if prev_gray.shape != gray.shape:
                prev_cmp = cv2.resize(prev_gray, (gray.shape[1], gray.shape[0]))
            else:
                prev_cmp = prev_gray
            raw_motion = float(np.mean(np.abs(gray.astype(np.float32) - prev_cmp.astype(np.float32))) / 255.0)

        time_gap = max(base_step, current_time - prev_time) if prev_gray is not None else base_step
        motion = float(min(1.0, raw_motion * 180.0 / max(time_gap, 0.25)))

        is_duplicate = prev_gray is not None and raw_motion < DUPLICATE_MOTION_THRESHOLD
        if is_duplicate or raw_motion < 0.01:
            faces = [dict(face) for face in prev_faces]
            face_activity = 0.0
        else:
            face_scale = min(1.0, FACE_SCAN_WIDTH / float(max(1, fw)))
            face_w, face_h = max(24, int(fw * face_scale)), max(24, int(fh * face_scale))
            face_small = cv2.resize(frame, (face_w, face_h), interpolation=cv2.INTER_AREA) if (face_w, face_h) != (fw, fh) else frame
            faces = detector.detect(face_small)
            hists = [face_histogram(face_small, face) for face in faces]
            face_activity = 0.0
            if faces and prev_faces:
                prev_hists = [face_histogram(face_small, f) for f in prev_faces]
                comparisons: list[float] = []
                for hist in hists:
                    if hist is None:
                        continue
                    best = min(
                        (
                            float(cv2.compareHist(hist.astype(np.float32), old.astype(np.float32), cv2.HISTCMP_BHATTACHARYYA))
                            for old in prev_hists
                            if old is not None
                        ),
                        default=None,
                    )
                    if best is not None:
                        comparisons.append(best)
                if comparisons:
                    face_activity = float(np.mean(comparisons))
            prev_faces = [dict(face) for face in faces]

        scene_cut = False
        if prev_gray is not None and motion > 0.52:
            scene_cut = True

        curr_hist = cv2.calcHist([gray], [0], None, [32], [0, 256]).flatten().astype(np.float32)
        curr_hist /= max(1.0, float(curr_hist.sum()))
        hist_diff = 0.0
        if prev_gray is not None and prev_hist is not None and prev_hist.shape == curr_hist.shape:
            hist_diff = float(cv2.compareHist(prev_hist, curr_hist, cv2.HISTCMP_BHATTACHARYYA))
            if hist_diff > 0.35:
                scene_cut = True
        if prev_gray is not None:
            prev_hist = curr_hist
        cut_strength = max(motion, hist_diff)

        if scene_cut and current_time - last_cut_time >= 0.75:
            scene_cuts.append(current_time)
            last_cut_time = current_time
            # Widen sampling only for strong, spaced cuts found by the base pass.
            # This keeps dense work bounded on high-action videos.
            if is_base and cut_strength >= 0.6 and current_time - last_dense_trigger >= 8.0 and dense_frames < MAX_DENSE_FRAMES:
                dense_until = max(dense_until, current_time + DENSE_WINDOW_SECONDS)
                dense_phase = frame_idx % dense_frame_interval
                last_dense_trigger = current_time

        frame_record = {
            "time": round(current_time, 3),
            "motion": round(motion, 4),
            "face_count": len(faces),
            "faces": faces,
            "face_activity": round(face_activity, 4),
            "brightness": round(float(np.mean(gray)) / 255.0, 4),
            "sharpness": round(sharpness, 4),
            "scene_cut": bool(scene_cut),
        }
        frames.append(frame_record)
        if is_dense_sample:
            dense_frames += 1

        prev_gray = gray
        prev_time = current_time
        scanned += 1

        if is_base and not is_dense:
            next_base_time += base_step

        progress_counter += 1
        if progress_cb and (progress_counter % 5 == 0 or current_time >= duration - base_step):
            fraction = min(1.0, current_time / max(duration, 0.1))
            progress_cb(fraction, f"Scanning visuals {current_time:.0f}s/{duration:.0f}s ({len(frames)} frames)")

        frame_idx += 1

    cap.release()

    frames.sort(key=lambda f: f["time"])
    if not frames:
        warnings.append("No frames could be decoded for visual analysis.")
        return {
            "step": round(base_step, 3), "duration": round(duration, 3), "frames": [], "scene_cuts": scene_cuts,
            "scene_backend": "opencv-sampled", "visual_peaks": [], "scanned_frames": 0,
            "face_backend": detector.backend, "warnings": warnings,
            "summary": {"avg_motion": 0.0, "scene_cut_count": len(scene_cuts), "face_frame_ratio": 0.0, "avg_face_count": 0.0, "sharpness": 0.0},
        }

    times = np.array([f["time"] for f in frames], dtype=np.float32)
    motion_values = np.array([f["motion"] for f in frames], dtype=np.float32)
    face_act = np.array([f["face_activity"] for f in frames], dtype=np.float32)
    face_bonus = np.array([1.0 if f["face_count"] > 0 else 0.0 for f in frames], dtype=np.float32)
    cut_bonus = np.array([1.0 if f["scene_cut"] else 0.0 for f in frames], dtype=np.float32)
    m_hi = max(0.08, float(np.percentile(motion_values, 95)))
    motion_norm = np.clip(motion_values / m_hi, 0.0, 1.0)
    fa_hi = max(0.08, float(np.percentile(face_act, 95))) if float(np.max(face_act)) > 0 else 0.08
    face_norm = np.clip(face_act / fa_hi, 0.0, 1.0)
    visual_signal = np.clip(0.48 * motion_norm + 0.34 * face_norm + 0.1 * face_bonus + 0.22 * cut_bonus, 0.0, 1.0).astype(np.float32)
    cutoff = max(0.42, float(np.percentile(visual_signal, 76)))
    peaks = _peak_list(times, visual_signal, cutoff, min_sep=max(4.0, base_step * 3.0))

    scene_cut_count = len(scene_cuts) if scene_cuts else int(sum(1 for f in frames if f["scene_cut"]))
    face_frame_ratio = float(np.mean([1.0 if f["face_count"] > 0 else 0.0 for f in frames]))
    sharp_values = [f["sharpness"] * 650.0 for f in frames]
    summary = {
        "avg_motion": round(float(np.mean(motion_values)), 4),
        "scene_cut_count": int(scene_cut_count),
        "face_frame_ratio": round(face_frame_ratio, 4),
        "avg_face_count": round(float(np.mean([f["face_count"] for f in frames])), 3),
        "sharpness": round(float(np.mean([f["sharpness"] for f in frames])), 4),
        "laplacian_mean": round(float(np.mean(sharp_values)) if sharp_values else 0.0, 2),
    }
    return {
        "step": round(base_step, 3),
        "duration": round(duration, 3),
        "frames": frames,
        "scene_cuts": [round(float(c), 3) for c in scene_cuts],
        "scene_backend": "opencv-sampled",
        "visual_peaks": peaks,
        "scanned_frames": len(frames),
        "face_backend": detector.backend,
        "warnings": warnings,
        "summary": summary,
    }
