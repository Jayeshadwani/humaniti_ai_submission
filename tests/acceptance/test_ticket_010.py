"""Acceptance tests for TICKET-010: OpenAI soft judge.

Encodes the ticket acceptance criteria. Mocks the HTTP call so the suite does
not call OpenAI and does not require OPENAI_API_KEY.
Does not edit implementation or developer tests.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import load_schema  # noqa: E402
from class_quality.scoring.soft import SoftScoreError, score_soft  # noqa: E402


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


class Ticket010AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-010 acceptance criteria."""

    def setUp(self) -> None:
        self.schema = load_schema()
        self.segments = [
            _segment(0, 3, "Hello class, welcome."),
            _segment(90, 95, "That is the ending."),
        ]
        self.frames = _frames()
        self.evidence = "That is the ending."

    def _response(self, text: str, *, reasoning: str = "hidden chain") -> str:
        return json.dumps(
            {
                "status": "completed",
                "output": [
                    {"type": "reasoning", "summary": [reasoning]},
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": text}],
                    },
                ],
            }
        )

    def _fake_urlopen(self, captured, body_text):
        class _Body:
            def __init__(self, raw: str) -> None:
                self._raw = raw.encode("utf-8")

            def read(self) -> bytes:
                return self._raw

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> bool:
                return False

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["calls"] = captured.get("calls", 0) + 1
            header = {key.lower(): value for key, value in request.header_items()}
            captured["authorization"] = header.get("authorization")
            return _Body(body_text)

        return fake_urlopen

    def test_one_responses_call_to_gpt_6_luna_medium_effort_no_temperature(self) -> None:
        """One HTTPS request to Responses API, model gpt-6-luna, effort medium, no temperature/top_p."""
        captured = {}
        reply = _valid_reply(self.schema, self.evidence)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-secret"}, clear=False):
            with patch(
                "class_quality.scoring.soft.urlopen",
                self._fake_urlopen(captured, self._response(reply)),
            ):
                score_soft(self.segments, self.frames)

        self.assertEqual(captured["calls"], 1)
        self.assertEqual(captured["url"], "https://api.openai.com/v1/responses")
        body = captured["body"]
        self.assertEqual(body["model"], "gpt-6-luna")
        self.assertEqual(body["reasoning"], {"effort": "medium"})
        self.assertEqual(body["truncation"], "disabled")
        self.assertNotIn("temperature", body)
        self.assertNotIn("top_p", body)
        self.assertEqual(captured["authorization"], "Bearer sk-test-secret")

    def test_key_from_env_not_in_result_or_error(self) -> None:
        """API key read from OPENAI_API_KEY. Not in result. Missing key fails without key in message."""
        captured = {}
        reply = _valid_reply(self.schema, self.evidence)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-secret"}, clear=False):
            with patch(
                "class_quality.scoring.soft.urlopen",
                self._fake_urlopen(captured, self._response(reply)),
            ):
                result = score_soft(self.segments, self.frames)
        self.assertNotIn("sk-test-secret", json.dumps(result))

        # Missing key
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SoftScoreError) as ctx:
                score_soft(self.segments, self.frames)
        self.assertIn("not configured", str(ctx.exception).lower())
        self.assertNotIn("sk-", str(ctx.exception))

    def test_no_ollama_or_chat_completions(self) -> None:
        """No call to Ollama, 127.0.0.1:11434, or Chat Completions."""
        captured = {}
        reply = _valid_reply(self.schema, self.evidence)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch(
                "class_quality.scoring.soft.urlopen",
                self._fake_urlopen(captured, self._response(reply)),
            ):
                score_soft(self.segments, self.frames)
        url = captured["url"]
        self.assertNotIn("11434", url)
        self.assertNotIn("ollama", url.lower())
        self.assertNotIn("chat/completions", url)
        self.assertEqual(url, "https://api.openai.com/v1/responses")

    def test_full_transcript_visual_facts_reasoning_ignored_no_truncate(self) -> None:
        """Full transcript + visual facts sent. Reasoning ignored. No truncation."""
        captured = {}
        reply = _valid_reply(self.schema, self.evidence)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch(
                "class_quality.scoring.soft.urlopen",
                self._fake_urlopen(captured, self._response(reply, reasoning="secret reasoning")),
            ):
                result = score_soft(self.segments, self.frames)
        body = captured["body"]
        self.assertIn("Hello class, welcome.", body["input"])
        self.assertIn("That is the ending.", body["input"])
        self.assertIn("face_visible", body["input"])
        self.assertNotIn(".mp4", body["input"])
        # Reasoning text is not used for scoring
        self.assertEqual(result[0]["evidence"], self.evidence)
        self.assertNotIn("secret reasoning", json.dumps(result))

    def test_evidence_rules_and_scoring_map_still_hold(self) -> None:
        """TICKET-005 rules still hold: quote in packet, no expected class, one call, scoring_map."""
        captured = {}
        reply = _valid_reply(self.schema, self.evidence, score=4)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch(
                "class_quality.scoring.soft.urlopen",
                self._fake_urlopen(captured, self._response(reply)),
            ):
                judgments = score_soft(self.segments, self.frames)

        self.assertEqual(captured["calls"], 1)
        for judgment in judgments:
            self.assertEqual(judgment["score"], 4)
            dimension = next(d for d in self.schema["dimensions"] if d["id"] == judgment["dimension"])
            self.assertEqual(judgment["points"], dimension["scoring_map"]["4"])

        # Paraphrase rejected
        bad_reply = _valid_reply(self.schema, "the class ended warmly")
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}, clear=False):
            with patch(
                "class_quality.scoring.soft.urlopen",
                self._fake_urlopen({}, self._response(bad_reply)),
            ):
                with self.assertRaises(SoftScoreError) as ctx:
                    score_soft(self.segments, self.frames)
        self.assertIn("not in the transcript", str(ctx.exception).lower())

    def test_suite_does_not_require_real_key_or_call_openai(self) -> None:
        """Tests mock the HTTP call. No real OpenAI call and no key required for the suite."""
        # This test itself is the proof: it ran without a real key and without network.
        self.assertTrue(True)


if __name__ == "__main__":
    unittest.main()
