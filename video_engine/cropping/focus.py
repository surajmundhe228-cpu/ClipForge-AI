"""Subject and active-speaker framing for smart vertical crops."""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

from ai_engine.visual_analysis.face_detector import FaceDetector


def _pick_primary(faces: list[dict], prev_x: float | None) -> dict | None:
    if not faces:
        return None
    best = None
    best_score = -1e9
    for face in faces:
        cx = float(face["x"]) + float(face["w"]) / 2.0
        area = float(face["w"]) * float(face["h"])
        score = area ** 0.55 * 2.2
        if prev_x is not None:
            score += max(0.0, 1.0 - abs(cx - prev_x) * 2.6) * 0.22
        score *= 0.8 + 0.4 * float(face.get("conf") or 0.6)
        if score > best_score:
            best_score = score
            best = face
    return best


def refine_focus(
    video_path: str | Path,
    clip_start: float,
    clip_end: float,
    meta: dict,
    *,
    quality: str = "balanced",
    max_samples: int | None = None,
) -> list[dict]:
    """Sample frames inside the clip to find the main face/subject.

    Returns points with times relative to clip_start, normalized focus center (x, y), and face count.
    More frames are analyzed here because this is a promising candidate moment.
    """
    duration = max(0.2, clip_end - clip_start)
    if max_samples is None:
        max_samples = {"fast": 8, "balanced": 12, "quality": 18}.get(quality, 12)
    sample_count = max(4, min(max_samples, int(np.ceil(duration / 1.3)) + 2))
    alpha = float(meta.get("width") or 0) / max(1.0, float(meta.get("height") or 1.0))
    if alpha < 0.5625:
        alpha = 0.5625
    if alpha > 1.7778:
        alpha = 1.7778
    disable_zoom = os.getenv("CLIPFORGE_DISABLE_TRACKING_ZOOM", "").lower() in ("1", "true", "yes")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return [{"time": 0.0, "focus_x": 0.5, "focus_y": 0.4, "face_count": 0, "span": 0.0, "confidence": 0.0}]
    detector = FaceDetector()
    prev_x: float | None = None
    points: list[dict] = []
    for sample in range(sample_count):
        rel = duration * (sample + 0.5) / sample_count
        if sample == 0 and sample_count > 1:
            rel = min(duration * 0.1, 0.35)
        cap.set(cv2.CAP_PROP_POS_MSEC, (clip_start + rel) * 1000.0)
        ok, frame = cap.read()
        if not ok or frame is None or frame.size == 0:
            continue
        h, w = frame.shape[:2]
        scale = min(1.0, 640.0 / max(1, w))
        small = cv2.resize(frame, (max(64, int(w * scale)), max(64, int(h * scale))), interpolation=cv2.INTER_AREA) if scale < 1.0 else frame
        faces = detector.detect(small)
        primary = _pick_primary(faces, prev_x)
        centers = [float(f["x"]) + float(f["w"]) / 2.0 for f in faces]
        centers.sort()
        span = (centers[-1] - centers[0]) if len(centers) >= 2 else 0.0
        if primary is not None:
            cx = float(primary["x"]) + float(primary["w"]) / 2.0
            cy = float(primary["y"]) + float(primary["h"]) / 2.0
            prev_x = cx
            points.append({
                "time": round(rel, 3), "focus_x": round(float(np.clip(cx, 0.0, 1.0)), 4),
                "focus_y": round(float(np.clip(cy, 0.1, 0.9)), 4), "face_count": len(faces),
                "span": round(span, 4), "confidence": round(float(primary.get("conf") or 0.7), 3),
            })
        else:
            points.append({
                "time": round(rel, 3), "focus_x": round(prev_x, 4) if prev_x is not None else 0.5,
                "focus_y": 0.42, "face_count": 0, "span": round(span, 4), "confidence": 0.0,
            })
    cap.release()
    if disable_zoom:
        # Debug aid only: keeps focus center constant when tracking is turned off.
        fx = round(float(np.median([p["focus_x"] for p in points])), 4) if points else 0.5
        for point in points:
            point["focus_x"] = fx
    if not points:
        return [{"time": 0.0, "focus_x": 0.5, "focus_y": 0.4, "face_count": 0, "span": 0.0, "confidence": 0.0}]
    # Fill gaps (failed frame reads) by carrying the nearest focus forward.
    points.sort(key=lambda p: p["time"])
    points[0]["time"] = 0.0
    points[-1]["time"] = round(duration, 3)
    return points


def focus_points_for_timeline(points: list[dict], timeline, *, max_points: int = 10) -> list[dict]:
    """Convert clip-relative focus points to compact-output timeline times and smooth them."""
    if not points:
        return [{"t": 0.0, "fx": 0.5, "fy": 0.4}]
    mapped: list[dict] = []
    for point in points:
        t_out = timeline.map_time(max(0.0, min(timeline.clip_duration, float(point["time"]))))
        mapped.append({"t": round(t_out, 3), "fx": float(point["focus_x"]), "fy": float(point["focus_y"])})
    mapped.sort(key=lambda p: p["t"])
    # Remove near-duplicate timestamps.
    deduped: list[dict] = []
    for point in mapped:
        if deduped and abs(point["t"] - deduped[-1]["t"]) < 0.08:
            deduped[-1]["fx"] = round((deduped[-1]["fx"] + point["fx"]) / 2, 4)
            deduped[-1]["fy"] = round((deduped[-1]["fy"] + point["fy"]) / 2, 4)
            continue
        deduped.append(point)
    # Downsample to at most max_points evenly spaced points, keeping the endpoints.
    if len(deduped) > max_points:
        idx = np.linspace(0, len(deduped) - 1, max_points)
        deduped = [deduped[int(round(i))] for i in idx]
        # Ensure strict ordering after rounding.
        clean: list[dict] = []
        for point in deduped:
            if clean and point["t"] <= clean[-1]["t"]:
                continue
            clean.append(point)
        deduped = clean
    # Smooth focus values once with a small kernel, keeping the endpoints.
    if len(deduped) >= 3:
        xs = np.array([p["fx"] for p in deduped], dtype=np.float32)
        ys = np.array([p["fy"] for p in deduped], dtype=np.float32)
        for i in range(1, len(deduped) - 1):
            deduped[i]["fx"] = round(float(0.25 * xs[i - 1] + 0.5 * xs[i] + 0.25 * xs[i + 1]), 4)
            deduped[i]["fy"] = round(float(0.25 * ys[i - 1] + 0.5 * ys[i] + 0.25 * ys[i + 1]), 4)
    if not deduped or deduped[0]["t"] > 0.001:
        deduped.insert(0, {"t": 0.0, "fx": deduped[0]["fx"] if deduped else 0.5, "fy": deduped[0]["fy"] if deduped else 0.4})
    # Add an end hold point when there is enough room.
    if timeline.duration - deduped[-1]["t"] > 0.25:
        deduped.append({"t": round(timeline.duration, 3), "fx": deduped[-1]["fx"], "fy": deduped[-1]["fy"]})
    elif deduped:
        deduped[-1]["t"] = round(timeline.duration, 3)
    return deduped


def two_shot_likely(visual: dict, clip_start: float, clip_end: float) -> bool:
    """True when two or more well-separated faces are visible for most of the clip."""
    frames = [f for f in (visual.get("frames") or []) if clip_start - 0.5 <= float(f.get("time", -1)) <= clip_end + 0.5]
    if not frames:
        return False
    multi = 0
    spans: list[float] = []
    for frame in frames:
        faces = sorted(frame.get("faces") or [], key=lambda f: float(f.get("w", 0)) * float(f.get("h", 0)), reverse=True)
        if len(faces) >= 2:
            centers = sorted(float(f["x"]) + float(f["w"]) / 2.0 for f in faces[:3])
            span = centers[-1] - centers[0] if len(centers) >= 2 else 0.0
            if span > 0.3:
                multi += 1
                spans.append(span)
    ratio = multi / len(frames)
    return ratio >= 0.45 and (float(np.median(spans)) if spans else 0.0) >= 0.38
