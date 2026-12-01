"""One local judge call for every soft dimension.

The judge is only ``soft_judge`` in ``scoring_schema.json``: the local Ollama
model, its endpoint, temperature 0, and thinking off. The prompt is the schema
instruction, each dimension's ``prompt_guidance``, the full transcript, and
the visual facts. Nothing is truncated. If the packet does not fit the model's
context, the run fails. A response that omits a dimension, adds one, scores
outside that dimension's ``scoring_map``, or cites evidence that is not in the
transcript or the visual facts is rejected. A class name in the response is
ignored.
"""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from class_quality.schema import SchemaError, load_schema, validate_schema

# Room for the chat template and the JSON answer. This is not the context window.
_OUTPUT_RESERVE = 4096
_OLLAMA_DEFAULT_CONTEXT = 2048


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
    temperature = loaded["soft_judge"]["temperature"]
    limit = getattr(judge, "max_prompt_chars", None)
    if limit is not None and len(prompt) > int(limit):
        raise SoftScoreError("Prompt does not fit")
    raw = judge(prompt, temperature)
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
    """Send the full prompt to the schema's local Ollama model. One chat call."""
    judge = _soft_judge(load_schema())
    if float(temperature) != float(judge["temperature"]):
        raise SoftScoreError("Soft judge temperature must match the schema")
    endpoint = _endpoint(judge)
    tag = str(judge["ollama_tag"])
    info = _post(f"{endpoint}/api/show", {"model": tag})
    context = _model_context(info)
    if len(prompt.encode("utf-8")) + _OUTPUT_RESERVE > context:
        raise SoftScoreError("Prompt does not fit")
    result = _post(
        f"{endpoint}/api/chat",
        {
            "model": tag,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
            "think": judge["thinking"],
            "options": {
                "temperature": judge["temperature"],
                "num_ctx": context,
            },
        },
    )
    _reject_truncated(result, prompt)
    message = result.get("message") if isinstance(result, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise SoftScoreError("Local soft judge returned no JSON")
    return content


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
    _soft_judge(loaded)
    return loaded


def _soft_judge(schema: dict) -> dict:
    judge = schema.get("soft_judge")
    if not isinstance(judge, dict):
        raise SchemaError("Soft judge is missing")
    for key in ("model", "ollama_tag", "endpoint", "temperature", "thinking"):
        if key not in judge:
            raise SchemaError("Soft judge is missing")
    if judge.get("runtime") != "local_ollama":
        raise SchemaError("Soft judge must be local")
    if judge.get("thinking") is not False:
        raise SchemaError("Soft judge thinking must be off")
    try:
        if float(judge["temperature"]) != 0:
            raise SchemaError("Soft judge temperature must be 0")
    except (TypeError, ValueError) as exc:
        raise SchemaError("Soft judge temperature must be 0") from exc
    return judge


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


def _endpoint(judge: dict) -> str:
    endpoint = str(judge["endpoint"]).rstrip("/")
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise SoftScoreError("Soft judge endpoint is not local")
    if parsed.username or parsed.password or (parsed.path not in {"", "/"}):
        raise SoftScoreError("Soft judge endpoint is not local")
    return endpoint


def _model_context(info: dict) -> int:
    """Architecture context from the local model. Never the 2048 default."""
    model_info = info.get("model_info") if isinstance(info, dict) else None
    if not isinstance(model_info, dict):
        raise SoftScoreError("Prompt does not fit")
    lengths: list[int] = []
    for key, value in model_info.items():
        if not str(key).endswith("context_length"):
            continue
        try:
            lengths.append(int(value))
        except (TypeError, ValueError):
            continue
    if not lengths:
        raise SoftScoreError("Prompt does not fit")
    limit = max(lengths)
    if limit <= _OLLAMA_DEFAULT_CONTEXT:
        raise SoftScoreError("Prompt does not fit")
    return limit


def _reject_truncated(result: dict, prompt: str) -> None:
    evaluated = result.get("prompt_eval_count") if isinstance(result, dict) else None
    if isinstance(evaluated, int) and len(prompt) > _OLLAMA_DEFAULT_CONTEXT * 4 and evaluated <= _OLLAMA_DEFAULT_CONTEXT:
        raise SoftScoreError("Prompt does not fit")


def _post(url: str, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=600) as response:
            body = response.read().decode("utf-8")
    except HTTPError as exc:
        raise SoftScoreError("Local soft judge failed") from exc
    except URLError as exc:
        raise SoftScoreError("Local soft judge is not available") from exc
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError as exc:
        raise SoftScoreError("Local soft judge returned no JSON") from exc
    if not isinstance(parsed, dict):
        raise SoftScoreError("Local soft judge returned no JSON")
    return parsed


def _time(value: float) -> str:
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return str(number)
