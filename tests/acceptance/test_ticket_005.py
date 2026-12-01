"""Acceptance tests for TICKET-005: Soft Signal LLM Scoring.

Encodes the ticket acceptance criteria. Does not edit implementation or developer tests.
Uses a stand-in complete() so no model is downloaded.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import load_schema  # noqa: E402
from class_quality.scoring.soft import (  # noqa: E402
    SoftScoreError,
    build_prompt,
    score_soft,
)


def _segment(start: float, end: float, text: str) -> dict:
    return {"start": start, "end": end, "text": text}


def _frames() -> list[dict]:
    return [
        {
            "timestamp": 0,
            "background_clean": True,
            "face_visible": True,
            "lighting_adequate": True,
        },
        {
            "timestamp": 90,
            "background_clean": False,
            "face_visible": True,
            "lighting_adequate": False,
        },
    ]


def _valid_reply(schema: dict, evidence: str, score: int = 4) -> str:
    payload = {}
    for dimension in schema["dimensions"]:
        if dimension.get("type") != "soft":
            continue
        payload[dimension["id"]] = {
            "score": score,
            "observation": "Clear closing was present.",
            "evidence": evidence,
        }
    return json.dumps(payload)


class Ticket005AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-005 acceptance criteria."""

    def setUp(self) -> None:
        self.schema = load_schema()
        self.segments = [
            _segment(0, 3, "Hello class, welcome."),
            _segment(90, 95, "That is the ending."),
        ]
        self.frames = _frames()
        self.evidence = "That is the ending."

    def _complete(self, payload: str):
        calls = []

        def complete(prompt, temperature):
            calls.append((prompt, temperature))
            return payload

        complete.calls = calls
        return complete

    def test_single_local_call_full_transcript_no_truncate(self) -> None:
        """Single local call receives the full transcript; does not truncate."""
        complete = self._complete(_valid_reply(self.schema, self.evidence))
        score_soft(self.segments, self.frames, complete=complete)
        self.assertEqual(len(complete.calls), 1)
        prompt, _ = complete.calls[0]
        self.assertIn("Hello class, welcome.", prompt)
        self.assertIn("That is the ending.", prompt)
        # Full transcript present, not shortened
        self.assertLess(prompt.index("Hello class, welcome."), prompt.index("That is the ending."))

    def test_prompt_uses_schema_guidance_no_expected_class(self) -> None:
        """Prompt uses prompt_guidance from schema and does not include expected class."""
        prompt = build_prompt(self.segments, self.frames, self.schema)
        self.assertIn(self.schema["llm_soft_scoring_instruction"], prompt)
        for dimension in self.schema["dimensions"]:
            if dimension.get("type") == "soft":
                self.assertIn(dimension["prompt_guidance"], prompt)
        self.assertNotIn("Excellent", prompt)
        self.assertNotIn("expected class", prompt.lower())
        self.assertIn("Do not include a class", prompt)

    def test_temperature_zero_and_strict_json(self) -> None:
        """Temperature = 0, strict JSON output."""
        complete = self._complete(_valid_reply(self.schema, self.evidence))
        score_soft(self.segments, self.frames, complete=complete)
        _, temperature = complete.calls[0]
        self.assertEqual(temperature, 0)

        # Invalid JSON is rejected
        bad = self._complete("not json")
        with self.assertRaises(SoftScoreError):
            score_soft(self.segments, self.frames, complete=bad)

    def test_returns_0_to_5_scores_plus_evidence_mapped_via_scoring_map(self) -> None:
        """Returns 0–5 scores plus evidence; maps via scoring_map."""
        complete = self._complete(_valid_reply(self.schema, self.evidence, score=4))
        judgments = score_soft(self.segments, self.frames, complete=complete)
        soft_ids = [d["id"] for d in self.schema["dimensions"] if d["type"] == "soft"]
        self.assertEqual([j["dimension"] for j in judgments], soft_ids)
        for judgment in judgments:
            self.assertEqual(judgment["score"], 4)
            dimension = next(d for d in self.schema["dimensions"] if d["id"] == judgment["dimension"])
            self.assertEqual(judgment["points"], dimension["scoring_map"]["4"])
            self.assertEqual(judgment["evidence"], self.evidence)

    def test_evidence_must_be_quote_from_packet(self) -> None:
        """Evidence that is not a quote from the transcript or visual fact is rejected."""
        # Good evidence passes
        good = self._complete(_valid_reply(self.schema, "That is the ending."))
        score_soft(self.segments, self.frames, complete=good)

        # Paraphrase is rejected
        bad = self._complete(_valid_reply(self.schema, "the class ended warmly"))
        with self.assertRaises(SoftScoreError) as ctx:
            score_soft(self.segments, self.frames, complete=bad)
        self.assertIn("not in the transcript", str(ctx.exception).lower())

    def test_omitted_or_extra_dimension_rejected(self) -> None:
        """Missing or extra dimension is rejected."""
        payload = json.loads(_valid_reply(self.schema, self.evidence))
        del payload["structure"]
        missing = self._complete(json.dumps(payload))
        with self.assertRaises(SoftScoreError):
            score_soft(self.segments, self.frames, complete=missing)

        payload = json.loads(_valid_reply(self.schema, self.evidence))
        payload["extra"] = {"score": 3, "observation": "x", "evidence": self.evidence}
        extra = self._complete(json.dumps(payload))
        with self.assertRaises(SoftScoreError):
            score_soft(self.segments, self.frames, complete=extra)

    def test_class_from_model_is_ignored(self) -> None:
        """A class field from the model is ignored."""
        payload = json.loads(_valid_reply(self.schema, self.evidence))
        payload["class"] = "Excellent"
        complete = self._complete(json.dumps(payload))
        judgments = score_soft(self.segments, self.frames, complete=complete)
        self.assertEqual(len(judgments), 5)  # soft dimensions only

    def test_score_outside_map_rejected(self) -> None:
        """Score outside 0-5 / scoring_map is rejected."""
        payload = json.loads(_valid_reply(self.schema, self.evidence))
        payload["structure"]["score"] = 6
        bad = self._complete(json.dumps(payload))
        with self.assertRaises(SoftScoreError):
            score_soft(self.segments, self.frames, complete=bad)

    def test_soft_judge_config_from_schema(self) -> None:
        """Soft judge model, tag, endpoint, temperature, thinking come from schema."""
        judge = self.schema["soft_judge"]
        self.assertEqual(judge["ollama_tag"], "qwen3.6:35b")
        self.assertEqual(judge["endpoint"], "http://127.0.0.1:11434")
        self.assertEqual(judge["temperature"], 0)
        self.assertIs(judge["thinking"], False)
        self.assertEqual(judge["runtime"], "local_ollama")


if __name__ == "__main__":
    unittest.main()
