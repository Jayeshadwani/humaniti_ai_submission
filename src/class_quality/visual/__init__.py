"""Local frame sampling and visual labels. Does not score."""

from class_quality.visual.frames import (
    VisualSignalError,
    label_frame,
    sample_frames,
    sample_timestamps,
    summarize_frames,
)

__all__ = [
    "VisualSignalError",
    "label_frame",
    "sample_frames",
    "sample_timestamps",
    "summarize_frames",
]
