"""Load scoring_schema.json. Refuse a schema whose weights or class keys are wrong."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

_CLASS_KEYS = ("excellent", "good", "average", "poor")
_CLOSE_PERCENT = re.compile(r"final\s+(\d+(?:\.\d+)?)\s+percent", re.IGNORECASE)
_CLOSE_SECONDS = re.compile(r"final\s+(\d+(?:\.\d+)?)\s+seconds", re.IGNORECASE)


class SchemaError(Exception):
    """The scoring schema is missing or does not meet the startup rules."""


def load_schema(path: Path | None = None) -> dict:
    schema_path = path or Path(__file__).resolve().parents[2] / "scoring_schema.json"
    try:
        data = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SchemaError("Cannot read scoring schema") from exc
    validate_schema(data)
    return data


def validate_schema(data: dict) -> None:
    try:
        dimensions = data["dimensions"]
        total_scale = float(data["total_scale"])
        thresholds = data["class_thresholds"]
        block = data["hard_signal_computation"]
        close_window = block["close_window"]
        threshold = float(block["visual_majority_threshold"])
        phrases = block["homework_phrases_anywhere"]
        words = block["homework_single_words_in_close_only"]
    except (KeyError, TypeError, ValueError) as exc:
        raise SchemaError("Scoring schema is missing a required field") from exc
    if not isinstance(dimensions, list) or not dimensions:
        raise SchemaError("Scoring schema has no dimensions")
    try:
        weight_sum = sum(float(item["weight"]) for item in dimensions)
    except (KeyError, TypeError, ValueError) as exc:
        raise SchemaError("Scoring schema dimension weight is missing") from exc
    if not math.isclose(weight_sum, total_scale, abs_tol=1e-9):
        raise SchemaError("Dimension weights do not sum to total_scale")
    if not isinstance(thresholds, dict):
        raise SchemaError("Scoring schema class thresholds are missing")
    for key in _CLASS_KEYS:
        if key not in thresholds:
            raise SchemaError(f"Class key is missing: {key}")
    if not 0.0 <= threshold <= 1.0:
        raise SchemaError("Visual majority threshold is invalid")
    if not isinstance(phrases, list) or not isinstance(words, list):
        raise SchemaError("Homework phrase and word lists must stay separate")
    if _CLOSE_PERCENT.search(str(close_window)) is None or _CLOSE_SECONDS.search(str(close_window)) is None:
        raise SchemaError("Close window is not defined in the scoring schema")
