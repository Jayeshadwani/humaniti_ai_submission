"""One local judge call for every soft dimension. No hosted API.

The prompt is the schema instruction, each dimension's ``prompt_guidance``, the
full transcript, and the visual facts. Nothing is truncated. A response that
omits a dimension, adds one, scores outside that dimension's ``scoring_map``,
or cites evidence that is not in the transcript or the visual facts is rejected.
A class name in the response is ignored.
"""

from __future__ import annotations

import json
import os

from class_quality.schema import SchemaError, load_schema, validate_schema

_MAX_OUTPUT_TOKENS = 1024
_TEMPLATE_MARGIN = 32
_MODEL = None
_MODEL_KEY: tuple[str, int] | None = None


class SoftScoreError(Exception):
    """The soft judge could not score this class."""


def score_soft(
    segments: list[dict],
    frames: list[dict] | dict,
    *,
    schema: dict | None = None,
    complete=None,
) -> list[dict]:
    """Return one judgment per soft dimension, in schema order.

    Each item is ``dimension``, integer ``score``, mapped ``points``,
    ``observation``, and ``evidence``.
    """
    loaded = _schema(schema)
    prompt = build_prompt(segments, frames, loaded)
    judge = local_complete if complete is None else complete
    limit = getattr(judge, "max_prompt_chars", None)
    if limit is not None and len(prompt) > int(limit):
        raise SoftScoreError("Prompt does not fit")
    raw = judge(prompt, 0)
    return _judgments(raw, segments, visual_facts(frames, loaded), loaded)


def build_prompt(segments: list[dict], frames: list[dict] | dict, schema: dict) -> str:
    """The full packet. This function does not shorten the transcript."""
    facts = visual_facts(frames, schema)
    lines = [
        str(schema["llm_soft_scoring_instruction"]),
        "",
        "Return one JSON object and nothing else.",
        "Each key must be one of the dimension ids below.",
        'Each value must have integer "score", "observation", and "evidence".',
        "Do not include a class.",
        "",
    ]
    for dimension in _soft_dimensions(schema):
        lines.append(f"{dimension['id']} — {dimension['name']}")
        lines.append(str(dimension["prompt_guidance"]))
        lines.append("")
    lines.append("Transcript:")
    if not segments:
        lines.append("(empty)")
    for segment in sorted(segments or [], key=lambda item: float(item["start"])):
        text = str(segment.get("text") or "")
        lines.append(f"[{_time(segment['start'])}-{_time(segment['end'])}] {text}")
    lines.append("")
    lines.append("Visual facts:")
    lines.append(facts)
    return "\n".join(lines)


def visual_facts(frames: list[dict] | dict, schema: dict) -> str:
    """Visual notes the judge may quote. Built from every supplied frame."""
    rows = _frame_rows(frames)
    if not rows:
        return "No frames were sampled."
    signal_ids = _signal_ids(schema)
    lines = []
    for signal in signal_ids:
        hits: list[float] = []
        for frame in rows:
            if signal not in frame:
                raise SoftScoreError(f"Frame is missing {signal}")
            if frame[signal]:
                hits.append(float(frame["timestamp"]))
        if hits:
            stamps = ", ".join(_time(stamp) for stamp in hits)
            lines.append(f"{signal} was true on {len(hits)} of {len(rows)} frames at {stamps}.")
        else:
            lines.append(f"{signal} was true on 0 of {len(rows)} frames.")
    return "\n".join(lines)


def local_complete(prompt: str, temperature: float) -> str:
    """Run the prompt on a local llama.cpp model. Raises if it does not fit."""
    if temperature != 0:
        raise SoftScoreError("Soft judge temperature must be 0")
    model = _llama()
    tokens = model.tokenize(prompt.encode("utf-8"), add_bos=True)
    if len(tokens) + _MAX_OUTPUT_TOKENS + _TEMPLATE_MARGIN > model.n_ctx():
        raise SoftScoreError("Prompt does not fit")
    result = model.create_chat_completion(
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=_MAX_OUTPUT_TOKENS,
        response_format={"type": "json_object"},
    )
    try:
        return str(result["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise SoftScoreError("Local soft judge returned no JSON") from exc


def _schema(schema: dict | None) -> dict:
    if schema is None:
        loaded = load_schema()
    else:
        validate_schema(schema)
        loaded = schema
    for dimension in _soft_dimensions(loaded):
        if dimension.get("measurement") != "llm_score_0_to_5":
            raise SchemaError("Unsupported soft measurement")
        if not isinstance(dimension.get("scoring_map"), dict) or not dimension["scoring_map"]:
            raise SchemaError("Soft scoring map is missing")
        if "prompt_guidance" not in dimension:
            raise SchemaError("Soft prompt guidance is missing")
    if "llm_soft_scoring_instruction" not in loaded:
        raise SchemaError("Soft scoring instruction is missing")
    return loaded


def _soft_dimensions(schema: dict) -> list[dict]:
    return [item for item in schema["dimensions"] if item.get("type") == "soft"]


def _signal_ids(schema: dict) -> list[str]:
    for dimension in schema["dimensions"]:
        if dimension.get("id") == "visual_production":
            return [item["id"] for item in dimension["sub_signals"]]
    raise SchemaError("Visual signals are missing from the scoring schema")


def _frame_rows(frames: list[dict] | dict) -> list[dict]:
    if isinstance(frames, dict):
        return list(frames.get("frames") or [])
    return list(frames or [])


def _judgments(raw: str, segments: list[dict], facts: str, schema: dict) -> list[dict]:
    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise SoftScoreError("Soft judge returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise SoftScoreError("Soft judge returned invalid JSON")
    if "class" in payload and not isinstance(payload["class"], dict):
        payload = {key: value for key, value in payload.items() if key != "class"}
    expected = [item["id"] for item in _soft_dimensions(schema)]
    if set(payload) != set(expected):
        missing = [item for item in expected if item not in payload]
        extra = [item for item in payload if item not in expected]
        if missing:
            raise SoftScoreError("Soft judge omitted a dimension")
        raise SoftScoreError("Soft judge added a dimension")
    packet = _packet(segments, facts)
    judgments = []
    for dimension in _soft_dimensions(schema):
        body = payload[dimension["id"]]
        if not isinstance(body, dict):
            raise SoftScoreError("Soft judge returned invalid JSON")
        score = _score(body.get("score"), dimension["scoring_map"])
        observation = body.get("observation")
        evidence = body.get("evidence")
        if not isinstance(observation, str) or not observation.strip():
            raise SoftScoreError("Soft judge observation is missing")
        if not isinstance(evidence, str) or not evidence.strip():
            raise SoftScoreError("Soft judge evidence is missing")
        if evidence.strip().casefold() not in packet.casefold():
            raise SoftScoreError("Soft judge evidence is not in the transcript or the visual notes")
        judgments.append(
            {
                "dimension": dimension["id"],
                "score": score,
                "points": _number(dimension["scoring_map"][str(score)]),
                "observation": observation.strip(),
                "evidence": evidence.strip(),
            }
        )
    return judgments


def _score(value, scoring_map: dict) -> int:
    try:
        valid = {int(key) for key in scoring_map}
    except (TypeError, ValueError) as exc:
        raise SchemaError("Soft scoring map is missing") from exc
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SoftScoreError("Soft judge score is outside the schema map")
    if isinstance(value, float) and not value.is_integer():
        raise SoftScoreError("Soft judge score is outside the schema map")
    score = int(value)
    if score not in valid:
        raise SoftScoreError("Soft judge score is outside the schema map")
    return score


def _packet(segments: list[dict], facts: str) -> str:
    parts = [str(segment.get("text") or "") for segment in segments or []]
    parts.append(facts)
    return "\n".join(parts)


def _number(value) -> float | int:
    number = float(value)
    if number.is_integer():
        return int(number)
    return number


def _time(value: float) -> str:
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return str(number)


def _llama():
    global _MODEL, _MODEL_KEY
    path = os.environ.get("SOFT_MODEL_PATH")
    if not path:
        raise SoftScoreError("Local soft model is not configured")
    n_ctx = int(os.environ.get("SOFT_MODEL_N_CTX", "0") or "0")
    key = (path, n_ctx)
    if _MODEL is not None and _MODEL_KEY == key:
        return _MODEL
    try:
        from llama_cpp import Llama
    except ImportError as exc:
        raise SoftScoreError("Local soft model is not installed") from exc
    kwargs = {"model_path": path, "verbose": False}
    if n_ctx > 0:
        kwargs["n_ctx"] = n_ctx
    _MODEL = Llama(**kwargs)
    _MODEL_KEY = key
    return _MODEL
