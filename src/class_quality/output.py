"""Package the final assessment. No scoring and no model call.

The class, total, and dimension points come from aggregation. Evidence is
copied from the hard-rule sentences and the soft judgments. A bullet that
does not cite a quote, a timestamp, or a visual fact is rejected.
"""

from __future__ import annotations

from class_quality.schema import SchemaError, load_schema, validate_schema

_GENERIC = {
    "good interaction",
    "good class",
    "nice work",
    "well done",
    "great job",
    "poor interaction",
    "good",
    "bad",
    "average",
    "fine",
}
_CLASS_IDS = ("excellent", "good", "average", "poor")


class OutputError(Exception):
    """The assessment cannot be packaged without inventing evidence."""


def package_output(
    aggregate_result: dict,
    hard_evidence: dict[str, str],
    soft_judgments: list[dict],
    *,
    schema: dict | None = None,
) -> dict:
    """Return the schema output: class, total, dimension scores, and evidence."""
    loaded = _schema(schema)
    dimensions = loaded["dimensions"]
    scores = _scores(aggregate_result, dimensions)
    label = aggregate_result.get("class")
    if label not in _CLASS_IDS:
        raise OutputError("Class is missing")
    if not isinstance(aggregate_result.get("ceiling_applied"), bool):
        raise OutputError("Face ceiling flag is missing")
    if aggregate_result["ceiling_applied"] and label == "excellent":
        raise OutputError("Face ceiling flag is missing")
    ceiling = str(aggregate_result.get("evidence") or "").strip()
    by_soft = _soft_by_id(soft_judgments, dimensions)
    bullets = []
    for dimension in dimensions:
        dimension_id = dimension["id"]
        if dimension.get("type") == "hard":
            observation, evidence = _hard_bullet(
                dimension_id,
                hard_evidence,
                ceiling if dimension_id == "visual_production" and aggregate_result["ceiling_applied"] else "",
            )
        else:
            observation, evidence = _soft_bullet(by_soft[dimension_id])
        if _is_generic(observation):
            raise OutputError("Observation is not specific")
        bullets.append(
            {
                "dimension": dimension_id,
                "observation": observation,
                "evidence": evidence,
            }
        )
    if len(bullets) < 4:
        raise OutputError("Evidence is missing")
    return {
        "class": label,
        "total_score": aggregate_result["total_score"],
        "dimension_scores": scores,
        "ceiling_applied": aggregate_result["ceiling_applied"],
        "evidence": bullets,
    }


def _schema(schema: dict | None) -> dict:
    if schema is None:
        loaded = load_schema()
    else:
        validate_schema(schema)
        loaded = schema
    output = loaded.get("output_schema")
    if not isinstance(output, dict) or "evidence" not in output or "dimension_scores" not in output:
        raise SchemaError("Output schema is missing")
    return loaded


def _scores(aggregate_result: dict, dimensions: list[dict]) -> dict:
    raw = aggregate_result.get("dimension_scores")
    ids = [item["id"] for item in dimensions]
    if not isinstance(raw, dict) or set(raw) != set(ids):
        raise OutputError("Dimension scores do not match the schema")
    if "total_score" not in aggregate_result:
        raise OutputError("Total score is missing")
    return {key: raw[key] for key in ids}


def _soft_by_id(judgments: list[dict], dimensions: list[dict]) -> dict[str, dict]:
    expected = [item["id"] for item in dimensions if item.get("type") == "soft"]
    if not isinstance(judgments, list):
        raise OutputError("Soft evidence is missing")
    found: dict[str, dict] = {}
    for item in judgments:
        if not isinstance(item, dict) or "dimension" not in item:
            raise OutputError("Soft evidence is missing")
        dimension_id = item["dimension"]
        if dimension_id in found or dimension_id not in expected:
            raise OutputError("Soft evidence does not match the schema")
        found[dimension_id] = item
    if set(found) != set(expected):
        raise OutputError("Soft evidence is missing")
    return found


def _hard_bullet(dimension_id: str, hard_evidence: dict, ceiling: str) -> tuple[str, str]:
    if not isinstance(hard_evidence, dict) or dimension_id not in hard_evidence:
        raise OutputError("Hard evidence is missing")
    evidence = str(hard_evidence[dimension_id]).strip()
    if not evidence:
        raise OutputError("Hard evidence is missing")
    if ceiling and ceiling not in evidence:
        evidence = f"{evidence} {ceiling}"
    observation = _hard_observation(evidence)
    return observation, evidence


def _hard_observation(evidence: str) -> str:
    if evidence.casefold().startswith("the transcript was empty"):
        return "The transcript was empty, so no homework phrase or close-window word was found."
    if evidence.startswith('"'):
        parts = evidence.split('"', 2)
        if len(parts) >= 2 and parts[1].strip():
            return f'The teacher said "{parts[1].strip()}".'
    sentence = evidence.split(". ")[0].strip()
    if not sentence.endswith("."):
        sentence = sentence.rstrip(".") + "."
    return sentence


def _soft_bullet(judgment: dict) -> tuple[str, str]:
    evidence = str(judgment.get("evidence") or "").strip()
    if not evidence:
        raise OutputError("Soft evidence is missing")
    observation = str(judgment.get("observation") or "").strip()
    if _is_generic(observation):
        observation = f'The recording includes "{evidence}".'
    return observation, evidence


def _is_generic(text: str) -> bool:
    folded = " ".join(text.casefold().strip().rstrip(".").split())
    return folded in _GENERIC
