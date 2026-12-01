"""Sample frames across a class and label them locally.

Vision model: OpenCV YuNet, file ``face_detection_yunet_2023mar.onnx``, CPU only.
The sampling interval and the majority threshold come from ``scoring_schema.json``.
This module does not assign points or a class, and it does not call a hosted API.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

# Detector settings. These are not class cutoffs and they are not in the schema.
_YUNET_SCORE_THRESHOLD = 0.9
_YUNET_NMS_THRESHOLD = 0.3
_FACE_LUMINANCE_MIN = 70.0
_BORDER_FRACTION = 0.15
_BORDER_STD_MAX = 25.0
_BORDER_EDGE_MAX = 0.05

_SIGNAL_IDS = ("background_clean", "face_visible", "lighting_adequate")
_DETECTOR: cv2.FaceDetectorYN | None = None


class VisualSignalError(Exception):
    """The recording could not be sampled or labelled locally."""


def sample_timestamps(duration_seconds: float, interval_seconds: float) -> list[float]:
    """Grid from the start of the file up to, but not including, the end.

    A class that lasts three intervals yields the start, one interval in, and
    two intervals in. The grid covers the whole timeline, not a prefix taken
    from the opening only.
    """
    if duration_seconds <= 0 or interval_seconds <= 0:
        return []
    timestamps: list[float] = []
    index = 0
    while True:
        timestamp = index * interval_seconds
        if timestamp >= duration_seconds:
            break
        timestamps.append(float(timestamp))
        index += 1
    return timestamps


def label_frame(image: np.ndarray) -> dict[str, bool]:
    """Return the three yes/no labels for one frame. Same pixels, same labels."""
    bgr = _as_bgr(image)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    background_clean = _background_is_clean(gray)
    box = _largest_face(bgr)
    if box is None:
        return {
            "background_clean": background_clean,
            "face_visible": False,
            "lighting_adequate": False,
        }
    x, y, width, height = box
    face = gray[y : y + height, x : x + width]
    lit = face.size > 0 and float(face.mean()) >= _FACE_LUMINANCE_MIN
    return {
        "background_clean": background_clean,
        "face_visible": True,
        "lighting_adequate": lit,
    }


def summarize_frames(frames: list[dict[str, bool]], threshold: float) -> dict[str, object]:
    """Rates and inclusive majority. No frames is not a majority."""
    count = len(frames)
    rates: dict[str, float] = {}
    majority: dict[str, bool] = {}
    for key in _SIGNAL_IDS:
        if count == 0:
            rate = 0.0
            is_majority = False
        else:
            rate = sum(1 for frame in frames if frame[key]) / count
            is_majority = rate >= threshold
        rates[key] = rate
        majority[key] = is_majority
    return {"frame_count": count, "rates": rates, "majority": majority}


def sample_frames(video_path: str) -> dict[str, object]:
    """Sample the schema interval across the whole file and label each frame."""
    source = Path(video_path)
    if not source.is_file():
        raise VisualSignalError("Cannot read video")
    interval, threshold = load_visual_settings()
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        capture.release()
        raise VisualSignalError("Cannot read video")
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = float(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        if fps <= 0 or frame_count < 0:
            raise VisualSignalError("Cannot read video")
        duration = frame_count / fps
        frames: list[dict[str, object]] = []
        for timestamp in sample_timestamps(duration, interval):
            image = _read_at(capture, timestamp, fps, frame_count)
            labels = label_frame(image)
            frames.append({"timestamp": timestamp, **labels})
    finally:
        capture.release()
    summary = summarize_frames(frames, threshold)
    return {
        "duration_seconds": duration,
        "interval_seconds": interval,
        "majority_threshold": threshold,
        "frames": frames,
        **summary,
        "vision": {
            "name": "opencv-yunet-2023mar",
            "file": "face_detection_yunet_2023mar.onnx",
            "runtime": "local",
            "hosted_api": False,
        },
    }


def load_visual_settings() -> tuple[float, float]:
    """Return ``(interval_seconds, majority_threshold)`` from the schema file."""
    path = Path(__file__).resolve().parents[3] / "scoring_schema.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        block = data["hard_signal_computation"]
        interval = float(block["frame_sampling_interval_seconds"])
        threshold = float(block["visual_majority_threshold"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise VisualSignalError("Cannot read visual settings from scoring schema") from exc
    if interval <= 0 or not 0.0 <= threshold <= 1.0:
        raise VisualSignalError("Visual settings in the scoring schema are invalid")
    return interval, threshold


def _as_bgr(image: np.ndarray) -> np.ndarray:
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        raise VisualSignalError("Cannot read frame")
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim == 3 and image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    if image.ndim == 3 and image.shape[2] == 3:
        return image
    raise VisualSignalError("Cannot read frame")


def _background_is_clean(gray: np.ndarray) -> bool:
    height, width = gray.shape
    mask = np.ones((height, width), dtype=bool)
    top = int(height * _BORDER_FRACTION)
    bottom = int(height * (1.0 - _BORDER_FRACTION))
    left = int(width * _BORDER_FRACTION)
    right = int(width * (1.0 - _BORDER_FRACTION))
    if bottom > top and right > left:
        mask[top:bottom, left:right] = False
    border = gray[mask]
    if border.size == 0:
        return False
    edges = cv2.Canny(gray, 100, 200)
    edge_ratio = float(edges[mask].mean()) / 255.0
    return float(border.std()) <= _BORDER_STD_MAX and edge_ratio <= _BORDER_EDGE_MAX


def _largest_face(bgr: np.ndarray) -> tuple[int, int, int, int] | None:
    height, width = bgr.shape[:2]
    detector = _detector_for(width, height)
    ok, faces = detector.detect(bgr)
    if not ok or faces is None or len(faces) == 0:
        return None
    areas = faces[:, 2] * faces[:, 3]
    best = faces[int(np.argmax(areas))]
    x = max(0, int(round(float(best[0]))))
    y = max(0, int(round(float(best[1]))))
    box_w = max(0, int(round(float(best[2]))))
    box_h = max(0, int(round(float(best[3]))))
    box_w = min(box_w, width - x)
    box_h = min(box_h, height - y)
    if box_w <= 0 or box_h <= 0:
        return None
    return x, y, box_w, box_h


def _detector_for(width: int, height: int) -> cv2.FaceDetectorYN:
    global _DETECTOR
    if _DETECTOR is None:
        model = Path(__file__).with_name("face_detection_yunet_2023mar.onnx")
        if not model.is_file():
            raise VisualSignalError("Local face model is missing")
        _DETECTOR = cv2.FaceDetectorYN.create(
            str(model),
            "",
            (width, height),
            _YUNET_SCORE_THRESHOLD,
            _YUNET_NMS_THRESHOLD,
            5000,
            cv2.dnn.DNN_BACKEND_OPENCV,
            cv2.dnn.DNN_TARGET_CPU,
        )
    _DETECTOR.setInputSize((width, height))
    return _DETECTOR


def _read_at(
    capture: cv2.VideoCapture,
    timestamp: float,
    fps: float,
    frame_count: float,
) -> np.ndarray:
    index = int(round(timestamp * fps))
    last = max(int(frame_count) - 1, 0)
    if index > last:
        index = last
    capture.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, frame = capture.read()
    if not ok or frame is None:
        raise VisualSignalError("Cannot read frame")
    return frame
