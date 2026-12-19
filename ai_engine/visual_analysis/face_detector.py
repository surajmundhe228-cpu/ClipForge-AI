"""Face detection: MediaPipe when available, OpenCV Haar cascade as an automatic fallback."""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np


class FaceDetector:
    def __init__(self) -> None:
        self.backend = "opencv-haar"
        self._mp_detector: Any = None
        self._frontal = None
        self._profile = None
        try:
            import mediapipe as mp  # type: ignore

            solutions = getattr(mp, "solutions", None)
            if solutions is not None and hasattr(solutions, "face_detection"):
                self._mp_detector = solutions.face_detection.FaceDetection(
                    model_selection=1, min_detection_confidence=0.5,
                )
                self.backend = "mediapipe"
            else:
                raise RuntimeError("MediaPipe solutions API is not present in this version")
        except Exception:  # noqa: BLE001
            self._mp_detector = None
        if self._mp_detector is None:
            base = getattr(cv2, "data", None)
            haar_dir = getattr(base, "haarcascades", "") if base else ""
            frontal_path = f"{haar_dir}haarcascade_frontalface_default.xml"
            profile_path = f"{haar_dir}haarcascade_profileface.xml"
            self._frontal = cv2.CascadeClassifier(frontal_path)
            self._profile = cv2.CascadeClassifier(profile_path)

    def detect(self, frame_bgr: np.ndarray) -> list[dict]:
        h, w = frame_bgr.shape[:2]
        if h == 0 or w == 0:
            return []
        if self._mp_detector is not None:
            try:
                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                result = self._mp_detector.process(rgb)
                faces: list[dict] = []
                for detection in (result.detections or []):
                    box = detection.location_data.relative_bounding_box
                    x = max(0.0, float(box.xmin))
                    y = max(0.0, float(box.ymin))
                    fw = min(1.0 - x, float(box.width))
                    fh = min(1.0 - y, float(box.height))
                    if fw > 0.015 and fh > 0.015:
                        faces.append({"x": round(x, 4), "y": round(y, 4), "w": round(fw, 4), "h": round(fh, 4), "conf": round(float(detection.score[0]) if detection.score else 0.6, 3)})
                return faces[:8]
            except Exception:  # noqa: BLE001
                self._mp_detector = None
        if self._frontal is None or self._frontal.empty():
            return []
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        min_size = (max(24, int(w * 0.045)), max(24, int(h * 0.045)))
        boxes = self._frontal.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=5, minSize=min_size)
        found: list[tuple[int, int, int, int, float]] = [(int(x), int(y), int(bw), int(bh), 0.75) for x, y, bw, bh in boxes]
        if len(found) == 0 and self._profile is not None and not self._profile.empty():
            pboxes = self._profile.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=min_size)
            for x, y, bw, bh in pboxes:
                found.append((int(x), int(y), int(bw), int(bh), 0.55))
        faces = []
        for x, y, bw, bh, conf in found[:8]:
            faces.append({
                "x": round(x / w, 4), "y": round(y / h, 4), "w": round(bw / w, 4), "h": round(bh / h, 4), "conf": conf,
            })
        return faces


def face_histogram(frame_bgr: np.ndarray, face: dict) -> np.ndarray | None:
    h, w = frame_bgr.shape[:2]
    x = int(max(0, face["x"] * w))
    y = int(max(0, face["y"] * h))
    x2 = int(min(w, (face["x"] + face["w"]) * w))
    y2 = int(min(h, (face["y"] + face["h"]) * h))
    if x2 - x < 8 or y2 - y < 8:
        return None
    crop = frame_bgr[y:y2, x:x2]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 8], [0, 180, 0, 256]).flatten()
    total = float(hist.sum())
    return hist / total if total > 0 else None
