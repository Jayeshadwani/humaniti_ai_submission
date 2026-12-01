"""Run one recording through local stages and return the packaged assessment.

A failure raises. This module does not invent a class.
"""

from __future__ import annotations

from pathlib import Path

from class_quality.audio.transcribe import extract_audio, transcribe
from class_quality.output import package_output
from class_quality.schema import load_schema
from class_quality.scoring.aggregate import aggregate
from class_quality.scoring.hard import hard_evidence, score_hard
from class_quality.scoring.soft import score_soft
from class_quality.visual.frames import sample_frames

_TITLES = {
    "excellent": "Excellent",
    "good": "Good",
    "average": "Average",
    "poor": "Poor",
}


class PipelineError(Exception):
    """The recording could not be assessed."""


def run(video_path: str, progress=None) -> dict:
    """Transcribe, label frames, score, and package. One soft judge call."""
    source = Path(video_path) if video_path else None
    if source is None or not source.is_file():
        raise PipelineError("Cannot read video")
    _step(progress, 0.1, "Transcribing the full recording")
    audio_path = None
    try:
        audio_path = extract_audio(str(source))
        segments = transcribe(audio_path)
    finally:
        extracted = Path(audio_path) if audio_path else None
        if extracted is not None and extracted != source:
            extracted.unlink(missing_ok=True)
    _step(progress, 0.4, "Sampling frames across the class")
    visual = sample_frames(str(source))
    _step(progress, 0.6, "Scoring homework and visual production")
    points = score_hard(segments, visual, visual["duration_seconds"])
    notes = hard_evidence(segments, visual, visual["duration_seconds"])
    _step(progress, 0.75, "Judging every soft dimension")
    soft = score_soft(segments, visual)
    for item in soft:
        points[item["dimension"]] = item["points"]
    _step(progress, 0.9, "Totalling and packaging")
    packaged = package_output(aggregate(points, visual), notes, soft)
    _step(progress, 1.0, "Assessment ready")
    return packaged


def render_assessment(payload: dict) -> str:
    """Markdown for the page. The class is the packaged result."""
    names = {item["id"]: item["name"] for item in load_schema()["dimensions"]}
    title = _TITLES.get(str(payload.get("class")), str(payload.get("class")))
    lines = [f"# {title}", "", f"**Total:** {payload.get('total_score')}", ""]
    if payload.get("ceiling_applied"):
        lines.append("The face was not a majority, so this result is capped below Excellent.")
        lines.append("")
    for bullet in payload.get("evidence") or []:
        dimension = bullet.get("dimension")
        score = (payload.get("dimension_scores") or {}).get(dimension, "")
        heading = names.get(dimension, dimension)
        lines.append(f"## {heading} — {score}")
        lines.append("")
        lines.append(str(bullet.get("observation") or "").strip())
        lines.append("")
        lines.append(f"> {str(bullet.get('evidence') or '').strip()}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _step(progress, fraction: float, message: str) -> None:
    if progress is None:
        return
    try:
        progress(fraction, desc=message)
    except TypeError:
        progress(fraction, message)
