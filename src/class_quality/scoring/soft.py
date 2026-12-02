"""One soft-judge call for every soft dimension.

The judge is only ``soft_judge`` in ``scoring_schema.json``: ``gpt-6-luna``
on the OpenAI Responses API, reasoning effort medium. The prompt is the
schema instruction, each dimension's ``prompt_guidance``, the full transcript,
and the visual facts. Nothing is truncated. If the packet does not fit, the
run fails. Reasoning text is ignored. A response that omits a dimension, adds
one, scores outside that dimension's ``scoring_map``, or cites evidence that
is not in the transcript or the visual facts is rejected. A class name in the
response is ignored.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from class_quality.schema import SchemaError, load_schema, validate_schema

_CONTEXT_CODES = {"context_length_exceeded", "string_above_max_length"}
_QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')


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
    judge = complete
    limit = getattr(judge, "max_prompt_chars", None) if judge is not None else None
    if limit is not None and len(prompt) > int(limit):
        raise SoftScoreError("Prompt does not fit")
    if judge is None:
        raw = openai_complete(prompt, loaded)
    else:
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
        '"evidence" must be one string copied verbatim from the transcript or the visual facts.',
        "Do not return a list, an object, or an empty string for evidence.",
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


def openai_complete(prompt: str, schema: dict) -> str:
    """One HTTPS call to the schema's Responses endpoint. No video, no second call."""
    judge = _soft_judge(schema)
    key = os.environ.get(str(judge["api_key_env"]), "").strip()
    if not key:
        raise SoftScoreError("OpenAI API key is not configured")
    result = _post(
        _responses_endpoint(judge),
        {
            "model": judge["model"],
            "input": prompt,
            "reasoning": {"effort": judge["reasoning_effort"]},
            "truncation": "disabled",
            "text": {"format": {"type": str(judge.get("response_format") or "json_object")}},
        },
        key,
    )
    if result.get("status") == "incomplete":
        raise SoftScoreError("Prompt does not fit")
    return _output_text(result)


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
    for key in ("model", "runtime", "endpoint", "api_key_env", "reasoning_effort"):
        if not judge.get(key):
            raise SchemaError("Soft judge is missing")
    if judge.get("runtime") != "openai_responses":
        raise SchemaError("Soft judge must use the Responses API")
    if judge.get("reasoning_effort") != "medium":
        raise SchemaError("Soft judge reasoning effort must be medium")
    if str(judge.get("api_key_env")) != "OPENAI_API_KEY":
        raise SchemaError("Soft judge key variable is missing")
    _responses_endpoint(judge)
    return judge


def _responses_endpoint(judge: dict) -> str:
    endpoint = str(judge["endpoint"]).rstrip("/")
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or parsed.hostname != "api.openai.com":
        raise SchemaError("Soft judge endpoint is not the Responses API")
    if parsed.path.rstrip("/") != "/v1/responses":
        raise SchemaError("Soft judge endpoint is not the Responses API")
    if parsed.username or parsed.password or parsed.query:
        raise SchemaError("Soft judge endpoint is not the Responses API")
    return endpoint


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
        if not isinstance(observation, str) or not observation.strip():
            raise SoftScoreError("Soft judge observation is missing")
        evidence = _evidence_quote(body.get("evidence"), observation, packet, dimension["id"])
        judgments.append(
            {
                "dimension": dimension["id"],
                "score": score,
                "points": _number(dimension["scoring_map"][str(score)]),
                "observation": observation.strip(),
                "evidence": evidence,
            }
        )
    return judgments


def _evidence_quote(value, observation: str, packet: str, dimension_id: str) -> str:
    """One quote that appears in the packet. A list or a quote object is accepted."""
    candidates = _quote_candidates(value)
    if candidates:
        for candidate in candidates:
            matched = _quote_in_packet(candidate, packet) or _timestamp_in_recording(candidate, packet)
            if matched:
                return matched
        preview = " ".join(candidates[0].split())[:120]
        raise SoftScoreError(
            "Soft judge evidence is not in the transcript or the visual notes "
            f"for {dimension_id}: {preview}"
        )
    for span in _quoted_spans(observation):
        matched = _quote_in_packet(span, packet)
        if matched:
            return matched
    if _norm(observation) and _norm(observation) in _norm(packet):
        return observation.strip()
    raise SoftScoreError(f"Soft judge evidence is missing for {dimension_id}")


def _quote_candidates(value) -> list[str]:
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "“", "”"}:
            text = text[1:-1].strip()
        return [text] if text else []
    if isinstance(value, list):
        found: list[str] = []
        for item in value:
            found.extend(_quote_candidates(item))
        return found
    if isinstance(value, dict):
        found = []
        for key in ("evidence", "quote", "text", "citation", "content"):
            if key in value:
                found.extend(_quote_candidates(value[key]))
        return found
    return []


def _quoted_spans(text: str) -> list[str]:
    spans = []
    for match in _QUOTED.finditer(text):
        span = next(group for group in match.groups() if group)
        if span.strip():
            spans.append(span.strip())
    return spans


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
    lines = []
    for segment in sorted(segments or [], key=lambda item: float(item.get("start") or 0)):
        text = str(segment.get("text") or "")
        start = segment.get("start")
        end = segment.get("end")
        if start is not None and end is not None:
            lines.append(f"[{_time(float(start))}-{_time(float(end))}] {text}")
        if text:
            lines.append(text)
    lines.append(facts)
    return "\n".join(lines)


def _timestamp_in_recording(quote: str, packet: str) -> str | None:
    """A timestamp is evidence when it falls inside the recording."""
    timeline_end = _timeline_end(packet)
    if timeline_end <= 0:
        return None
    text = quote.strip()
    times = _cited_times(text)
    if not times or not _is_timestamp_only(text):
        return None
    if any(stamp < 0 or stamp > timeline_end + 2 for stamp in times):
        return None
    if times[0] > times[-1] + 1:
        return None
    return text


def _timeline_end(packet: str) -> float:
    ends = [float(end) for _start, end in re.findall(r"\[(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\]", packet)]
    return max(ends) if ends else 0.0


def _cited_times(text: str) -> list[float]:
    clocks = []
    for match in re.finditer(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", text):
        first = int(match.group(1))
        second = int(match.group(2))
        third = match.group(3)
        if third is None:
            clocks.append(float(first * 60 + second))
        else:
            clocks.append(float(first * 3600 + second * 60 + int(third)))
    if clocks:
        return clocks
    return [float(number) for number in re.findall(r"\d+(?:\.\d+)?", text)]


def _is_timestamp_only(text: str) -> bool:
    leftover = re.sub(r"\d+(?:\.\d+)?", " ", text)
    leftover = re.sub(r"\b(?:s|sec|secs|second|seconds|at|to|from)\b", " ", leftover, flags=re.IGNORECASE)
    return re.search(r"[A-Za-z]", leftover) is None


def _quote_in_packet(quote: str, packet: str) -> str | None:
    """Return the quote if its words appear, in order, in the packet."""
    source = _norm(packet)
    if _norm(quote) and _norm(quote) in source:
        return quote.strip()
    words = quote.split()
    for length in range(len(words), 2, -1):
        for start in range(len(words) - length + 1):
            chunk = " ".join(words[start : start + length])
            folded = _norm(chunk)
            if folded and folded in source:
                return chunk.strip()
    return None


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("_", " ")
    for mark in ("\u2018", "\u2019", "\u2032"):
        text = text.replace(mark, "'")
    text = re.sub(r"[^\w\s']", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _number(value) -> float | int:
    number = float(value)
    if number.is_integer():
        return int(number)
    return number


def _output_text(result: dict) -> str:
    direct = result.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    parts: list[str] = []
    for item in result.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for block in item.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "output_text":
                parts.append(str(block.get("text") or ""))
    text = "".join(parts).strip()
    if not text:
        raise SoftScoreError("Soft judge returned no JSON")
    return text


def _post(url: str, payload: dict, key: str) -> dict:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=180) as response:
            body = response.read().decode("utf-8")
    except HTTPError as exc:
        _raise_http(exc)
    except URLError as exc:
        raise SoftScoreError("Soft judge request failed") from exc
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError as exc:
        raise SoftScoreError("Soft judge returned no JSON") from exc
    if not isinstance(parsed, dict):
        raise SoftScoreError("Soft judge returned no JSON")
    return parsed


def _raise_http(exc: HTTPError) -> None:
    raw = exc.read().decode("utf-8", errors="replace")
    code = ""
    try:
        error = json.loads(raw).get("error") or {}
        code = str(error.get("code") or "")
    except json.JSONDecodeError:
        code = ""
    if code in _CONTEXT_CODES:
        raise SoftScoreError("Prompt does not fit") from exc
    raise SoftScoreError("Soft judge request failed") from exc


def _time(value: float) -> str:
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return str(number)
