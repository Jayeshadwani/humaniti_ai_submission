"""Homework and visual points from the schema. No model and no network.

``score_hard`` returns ``{dimension_id: score}`` for the hard dimensions only.
``hard_evidence`` returns one evidence string per those dimensions.
"""

from __future__ import annotations

import re

from class_quality.schema import SchemaError, load_schema, validate_schema

_VISUAL_BANDS = ("none", "one_majority", "two_majority", "all_three_majority")


class HardScoreError(Exception):
    """The hard-scoring inputs cannot be scored."""


def score_hard(
    segments: list[dict],
    frames: list[dict] | dict,
    duration_seconds: float,
    *,
    schema: dict | None = None,
) -> dict[str, float | int]:
    """Return points for hard dimensions only."""
    scores, _evidence = _evaluate(segments, frames, duration_seconds, schema)
    return scores


def hard_evidence(
    segments: list[dict],
    frames: list[dict] | dict,
    duration_seconds: float,
    *,
    schema: dict | None = None,
) -> dict[str, str]:
    """Return one evidence string per hard dimension."""
    _scores, evidence = _evaluate(segments, frames, duration_seconds, schema)
    return evidence


def _evaluate(segments, frames, duration_seconds, schema):
    loaded = _schema(schema)
    timeline = _timeline(segments, duration_seconds)
    close_at = _close_start(timeline, loaded)
    frame_rows = _frame_rows(frames)
    scores: dict[str, float | int] = {}
    evidence: dict[str, str] = {}
    for dimension in loaded["dimensions"]:
        if dimension.get("type") != "hard":
            continue
        measurement = dimension.get("measurement")
        if measurement == "binary":
            points, text = _homework(dimension, segments, close_at, loaded)
        elif measurement == "percentage_thresholds":
            points, text = _visual(dimension, frame_rows, loaded)
        else:
            raise SchemaError(f"Unsupported hard measurement: {measurement}")
        scores[dimension["id"]] = points
        evidence[dimension["id"]] = text
    return scores, evidence


def _schema(schema: dict | None) -> dict:
    if schema is None:
        return load_schema()
    validate_schema(schema)
    return schema


def _timeline(segments: list[dict], duration_seconds: float) -> float:
    try:
        timeline = float(duration_seconds)
    except (TypeError, ValueError) as exc:
        raise HardScoreError("Duration is missing") from exc
    if timeline < 0:
        raise HardScoreError("Duration is missing")
    for segment in segments or []:
        timeline = max(timeline, float(segment["end"]))
    return timeline


def _close_start(timeline: float, schema: dict) -> float:
    text = str(schema["hard_signal_computation"]["close_window"])
    percent_match = re.search(r"final\s+(\d+(?:\.\d+)?)\s+percent", text, re.IGNORECASE)
    seconds_match = re.search(r"final\s+(\d+(?:\.\d+)?)\s+seconds", text, re.IGNORECASE)
    if percent_match is None or seconds_match is None:
        raise SchemaError("Close window is not defined in the scoring schema")
    percent = float(percent_match.group(1))
    seconds = float(seconds_match.group(1))
    window = max(timeline * (percent / 100.0), seconds)
    return max(0.0, timeline - window)


def _frame_rows(frames: list[dict] | dict) -> list[dict]:
    if isinstance(frames, dict):
        rows = frames.get("frames", [])
    else:
        rows = frames
    return list(rows or [])


def _homework(dimension: dict, segments: list[dict], close_at: float, schema: dict) -> tuple[float | int, str]:
    block = schema["hard_signal_computation"]
    phrases = block["homework_phrases_anywhere"]
    words = block["homework_single_words_in_close_only"]
    scoring = dimension["scoring"]
    texts = [str(segment.get("text") or "").strip() for segment in segments or []]
    if not segments or not any(texts):
        return _points(scoring["false"]), "The transcript was empty."
    for segment in _ordered(segments):
        text = str(segment.get("text") or "")
        phrase = _phrase_in(text, phrases)
        if phrase is not None:
            return _points(scoring["true"]), _quote(phrase, segment)
    for segment in _ordered(segments):
        if float(segment["end"]) < close_at:
            continue
        text = str(segment.get("text") or "")
        word = _word_in(text, words)
        if word is not None:
            return _points(scoring["true"]), _quote(word, segment)
    return _points(scoring["false"]), (
        "No homework phrase was in the transcript, and no single homework word was in the close."
    )


def _visual(dimension: dict, frames: list[dict], schema: dict) -> tuple[float | int, str]:
    signal_ids = [item["id"] for item in dimension["sub_signals"]]
    threshold = float(schema["hard_signal_computation"]["visual_majority_threshold"])
    scoring = dimension["scoring"]
    count = len(frames)
    met = 0
    parts: list[str] = []
    for signal in signal_ids:
        if count == 0:
            hits: list[float] = []
            rate = 0.0
        else:
            hits = []
            for frame in frames:
                if signal not in frame:
                    raise HardScoreError(f"Frame is missing {signal}")
                if frame[signal]:
                    hits.append(float(frame["timestamp"]))
            rate = len(hits) / count
        if count > 0 and rate >= threshold:
            met += 1
        when = ""
        if hits:
            stamps = ", ".join(_format_time(stamp) for stamp in hits)
            when = f" at {stamps}"
        parts.append(f"{signal} was true on {len(hits)} of {count} frames{when}")
    if met >= len(_VISUAL_BANDS):
        raise SchemaError("No visual scoring band for this majority count")
    band = _VISUAL_BANDS[met]
    if band not in scoring:
        raise SchemaError(f"Visual scoring band is missing: {band}")
    if count == 0:
        summary = "No frames were sampled, so no visual signal is a majority."
    else:
        summary = f"{met} of {len(signal_ids)} signals met the majority threshold. " + ". ".join(parts) + "."
    return _points(scoring[band]), summary


def _ordered(segments: list[dict]) -> list[dict]:
    return sorted(segments, key=lambda segment: float(segment["start"]))


def _phrase_in(text: str, phrases: list[str]) -> str | None:
    folded = text.casefold()
    for phrase in phrases:
        if str(phrase).casefold() in folded:
            return str(phrase)
    return None


def _word_in(text: str, words: list[str]) -> str | None:
    for word in words:
        if re.search(rf"\b{re.escape(str(word))}\b", text, re.IGNORECASE):
            return str(word)
    return None


def _quote(hit: str, segment: dict) -> str:
    spoken = str(segment.get("text") or "").strip()
    return f'"{spoken}" at {_format_time(float(segment["start"]))}s includes "{hit}".'


def _points(value) -> float | int:
    number = float(value)
    if number.is_integer():
        return int(number)
    return number


def _format_time(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return str(value)
