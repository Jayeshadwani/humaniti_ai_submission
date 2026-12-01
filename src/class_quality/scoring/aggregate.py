"""Rounded total, class cutoff, and the face-majority ceiling.

The class comes only from the schema cutoffs and that ceiling. A class name
from the model is not an input. This module does not rescore the transcript.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from class_quality.schema import SchemaError, load_schema, validate_schema

_CLASS_ORDER = ("excellent", "good", "average", "poor")
_ROUNDING = re.compile(r"half_up_(\d+)_decimals")


class AggregateError(Exception):
    """The dimension scores or frames cannot be aggregated."""


def aggregate(
    dimension_scores: dict,
    frames: list[dict] | dict,
    *,
    schema: dict | None = None,
) -> dict:
    """Return the rounded total, the class, every dimension score, and the ceiling flag."""
    loaded = _schema(schema)
    ids = [item["id"] for item in loaded["dimensions"]]
    scores = _scores(dimension_scores, ids)
    places = _rounding_places(loaded)
    total = _round_half_up(sum(scores.values(), Decimal("0")), places)
    label = _class_for(total, loaded)
    hits, count = _face_hits(frames, loaded)
    threshold = Decimal(str(loaded["hard_signal_computation"]["visual_majority_threshold"]))
    majority = count > 0 and (Decimal(hits) / Decimal(count)) >= threshold
    ceiling_applied = False
    constraints = loaded["class_constraints"]
    cap = str(constraints["if_face_not_majority"])
    if constraints.get("excellent_requires_face_majority") and label == "excellent" and not majority:
        if _CLASS_ORDER.index(cap) <= _CLASS_ORDER.index(label):
            raise SchemaError("Face ceiling does not lower the class")
        label = cap
        ceiling_applied = True
    signal = str(constraints["face_signal"])
    return {
        "total_score": _number(total),
        "class": label,
        "dimension_scores": {key: _number(scores[key]) for key in ids},
        "ceiling_applied": ceiling_applied,
        "evidence": _evidence(signal, hits, count, ceiling_applied, label),
    }


def _schema(schema: dict | None) -> dict:
    if schema is None:
        loaded = load_schema()
    else:
        validate_schema(schema)
        loaded = schema
    thresholds = loaded.get("class_thresholds")
    constraints = loaded.get("class_constraints")
    if not isinstance(thresholds, dict) or not isinstance(constraints, dict):
        raise SchemaError("Class thresholds are missing")
    mins: list[Decimal] = []
    for key in ("excellent", "good", "average"):
        try:
            mins.append(Decimal(str(thresholds[key]["min"])))
        except (KeyError, TypeError, InvalidOperation) as exc:
            raise SchemaError("Class thresholds are not ordered") from exc
    if not mins[0] > mins[1] > mins[2]:
        raise SchemaError("Class thresholds are not ordered")
    cap = constraints.get("if_face_not_majority")
    if cap not in _CLASS_ORDER or "face_signal" not in constraints:
        raise SchemaError("Face ceiling is missing")
    if "visual_majority_threshold" not in loaded.get("hard_signal_computation", {}):
        raise SchemaError("Visual majority threshold is missing")
    _rounding_places(loaded)
    return loaded


def _scores(dimension_scores: dict, ids: list[str]) -> dict[str, Decimal]:
    if not isinstance(dimension_scores, dict) or set(dimension_scores) != set(ids):
        raise AggregateError("Dimension scores do not match the schema")
    parsed: dict[str, Decimal] = {}
    for key in ids:
        try:
            parsed[key] = Decimal(str(dimension_scores[key]))
        except (InvalidOperation, ValueError) as exc:
            raise AggregateError("Dimension score is missing") from exc
    return parsed


def _rounding_places(schema: dict) -> int:
    match = _ROUNDING.fullmatch(str(schema.get("total_rounding", "")))
    if match is None:
        raise SchemaError("Total rounding is not defined")
    return int(match.group(1))


def _round_half_up(total: Decimal, places: int) -> Decimal:
    quant = Decimal("1").scaleb(-places)
    return total.quantize(quant, rounding=ROUND_HALF_UP)


def _class_for(total: Decimal, schema: dict) -> str:
    thresholds = schema["class_thresholds"]
    if total >= Decimal(str(thresholds["excellent"]["min"])):
        return "excellent"
    if total >= Decimal(str(thresholds["good"]["min"])):
        return "good"
    if total >= Decimal(str(thresholds["average"]["min"])):
        return "average"
    return "poor"


def _face_hits(frames: list[dict] | dict, schema: dict) -> tuple[int, int]:
    signal = str(schema["class_constraints"]["face_signal"])
    if isinstance(frames, dict):
        rows = list(frames.get("frames") or [])
    else:
        rows = list(frames or [])
    hits = 0
    for frame in rows:
        if signal not in frame:
            raise AggregateError(f"Frame is missing {signal}")
        if frame[signal]:
            hits += 1
    return hits, len(rows)


def _evidence(signal: str, hits: int, count: int, ceiling_applied: bool, label: str) -> str:
    if count == 0:
        fact = f"No frames were sampled, so {signal} is not a majority."
    else:
        fact = f"{signal} was true on {hits} of {count} frames."
    if ceiling_applied:
        return (
            f"{fact} The cutoff would be excellent, and {signal} is below the majority "
            f"threshold, so the class is capped at {label}."
        )
    return fact


def _number(value: Decimal) -> float | int:
    if value == value.to_integral():
        return int(value)
    return float(format(value, "f"))
