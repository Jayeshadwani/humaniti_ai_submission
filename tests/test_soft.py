"""TICKET-005 developer tests. Not the acceptance gate. No model is downloaded."""

from __future__ import annotations

import copy
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import load_schema  # noqa: E402
from class_quality.scoring.soft import (  # noqa: E402
    SoftScoreError,
    build_prompt,
    score_soft,
    visual_facts,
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


def _reply(schema: dict, evidence: str, score: int = 4) -> str:
    payload = {}
    for dimension in schema["dimensions"]:
        if dimension.get("type") != "soft":
            continue
        payload[dimension["id"]] = {
            "score": score,
            "observation": "The closing line was present.",
            "evidence": evidence,
        }
    return json.dumps(payload)


class SoftJudgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = load_schema()
        self.segments = [
            _segment(0, 3, "Hello class, welcome."),
            _segment(90, 95, "That is the ending."),
        ]
        self.frames = _frames()

    def _complete(self, payload: str):
        calls = []

        def complete(prompt, temperature):
            calls.append((prompt, temperature))
            return payload

        complete.calls = calls
        return complete

    def test_one_call_gets_the_full_transcript_and_schema_guidance(self) -> None:
        evidence = "That is the ending."
        complete = self._complete(_reply(self.schema, evidence))
        result = score_soft(self.segments, self.frames, complete=complete)
        self.assertEqual(len(complete.calls), 1)
        prompt, temperature = complete.calls[0]
        self.assertEqual(temperature, 0)
        self.assertIn(self.schema["llm_soft_scoring_instruction"], prompt)
        self.assertIn("That is the ending.", prompt)
        self.assertLess(prompt.index("Hello class, welcome."), prompt.index("That is the ending."))
        for dimension in self.schema["dimensions"]:
            if dimension.get("type") == "soft":
                self.assertIn(dimension["prompt_guidance"], prompt)
        self.assertNotIn("17.6", prompt)
        self.assertNotIn("feedback sheet", prompt.casefold())
        self.assertNotIn("expected class", prompt.casefold())
        self.assertNotIn("class_thresholds", prompt)
        ids = [item["dimension"] for item in result]
        self.assertEqual(ids, [item["id"] for item in self.schema["dimensions"] if item["type"] == "soft"])
        self.assertNotIn("homework", ids)

    def test_maps_scores_through_the_schema(self) -> None:
        result = score_soft(
            self.segments,
            self.frames,
            complete=self._complete(_reply(self.schema, "That is the ending.", score=4)),
        )
        by_id = {item["dimension"]: item for item in result}
        interaction = next(item for item in self.schema["dimensions"] if item["id"] == "individual_interaction")
        self.assertEqual(by_id["individual_interaction"]["score"], 4)
        self.assertEqual(by_id["individual_interaction"]["points"], interaction["scoring_map"]["4"])
        self.assertNotIn("class", by_id)

    def test_changed_map_is_what_gets_returned(self) -> None:
        changed = copy.deepcopy(self.schema)
        for dimension in changed["dimensions"]:
            if dimension["id"] == "supporting_materials":
                dimension["scoring_map"]["3"] = 1.25
        payload = json.loads(_reply(changed, "That is the ending.", score=0))
        payload["supporting_materials"]["score"] = 3
        result = score_soft(
            self.segments,
            self.frames,
            schema=changed,
            complete=self._complete(json.dumps(payload)),
        )
        points = next(item["points"] for item in result if item["dimension"] == "supporting_materials")
        self.assertEqual(points, 1.25)

    def test_guidance_text_comes_from_the_schema(self) -> None:
        changed = copy.deepcopy(self.schema)
        for dimension in changed["dimensions"]:
            if dimension["id"] == "structure":
                dimension["prompt_guidance"] = "UNIQUE_GUIDANCE_MARKER"
        prompt = build_prompt(self.segments, self.frames, changed)
        self.assertIn("UNIQUE_GUIDANCE_MARKER", prompt)

    def test_visual_fact_is_accepted_and_a_paraphrase_is_rejected(self) -> None:
        facts = visual_facts(self.frames, self.schema)
        line = facts.splitlines()[-1]
        self.assertNotIn(line, "\n".join(segment["text"] for segment in self.segments))
        score_soft(self.segments, self.frames, complete=self._complete(_reply(self.schema, line)))
        with self.assertRaises(SoftScoreError) as caught:
            score_soft(
                self.segments,
                self.frames,
                complete=self._complete(_reply(self.schema, "The teacher was wonderful and inspiring.")),
            )
        self.assertIn("not in the transcript or the visual notes", str(caught.exception))

    def test_rejects_a_bad_response_without_a_second_call(self) -> None:
        cases = [
            _reply(self.schema, "That is the ending.").replace("structure", "not_a_dimension", 1),
            json.dumps({"structure": {"score": 4, "observation": "x", "evidence": "That is the ending."}}),
            _reply(self.schema, "That is the ending.").replace('"score": 4', '"score": 6', 1),
            _reply(self.schema, "That is the ending.").replace('"score": 4', '"score": 4.5', 1),
            "not json",
            "```json\n" + _reply(self.schema, "That is the ending.") + "\n```",
        ]
        for payload in cases:
            complete = self._complete(payload)
            with self.assertRaises(SoftScoreError):
                score_soft(self.segments, self.frames, complete=complete)
            self.assertEqual(len(complete.calls), 1)

    def test_class_name_from_the_model_is_ignored(self) -> None:
        payload = json.loads(_reply(self.schema, "Hello class, welcome."))
        payload["class"] = "excellent"
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(payload)))
        self.assertTrue(all(item["dimension"] != "class" for item in result))
        self.assertEqual(result[0]["score"], 4)

    def test_prompt_that_does_not_fit_is_not_truncated_or_sent(self) -> None:
        complete = self._complete(_reply(self.schema, "That is the ending."))
        complete.max_prompt_chars = 12
        with self.assertRaises(SoftScoreError) as caught:
            score_soft(self.segments, self.frames, complete=complete)
        self.assertIn("does not fit", str(caught.exception))
        self.assertEqual(complete.calls, [])

    def test_evidence_may_be_a_list_or_a_quote_object(self) -> None:
        listed = json.loads(_reply(self.schema, "That is the ending."))
        for body in listed.values():
            body["evidence"] = ["not in the packet", "That is the ending."]
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(listed)))
        self.assertTrue(all(item["evidence"] == "That is the ending." for item in result))

        nested = json.loads(_reply(self.schema, "That is the ending."))
        for body in nested.values():
            body["evidence"] = {"quote": "That is the ending."}
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(nested)))
        self.assertEqual(result[0]["evidence"], "That is the ending.")

        quoted = json.loads(_reply(self.schema, "That is the ending."))
        for body in quoted.values():
            body["evidence"] = None
            body["observation"] = 'The close used "That is the ending."'
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(quoted)))
        self.assertEqual(result[0]["evidence"], "That is the ending.")

        empty = json.loads(_reply(self.schema, "That is the ending."))
        for body in empty.values():
            body["evidence"] = None
            body["observation"] = "The close was warm."
        with self.assertRaises(SoftScoreError) as caught:
            score_soft(self.segments, self.frames, complete=self._complete(json.dumps(empty)))
        self.assertIn("evidence is missing", str(caught.exception))

    def test_quote_matches_despite_punctuation_or_a_timestamp(self) -> None:
        stamped = json.loads(_reply(self.schema, "That is the ending."))
        for body in stamped.values():
            body["evidence"] = "[90-95] That is the ending."
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(stamped)))
        self.assertIn("That is the ending.", result[0]["evidence"])

        punctuated = json.loads(_reply(self.schema, "That is the ending."))
        for body in punctuated.values():
            body["evidence"] = "That is the ending!"
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(punctuated)))
        self.assertIn("That is the ending", result[0]["evidence"])

        wrapped = json.loads(_reply(self.schema, "That is the ending."))
        for body in wrapped.values():
            body["evidence"] = "The teacher closed with: That is the ending, and then smiled."
        result = score_soft(self.segments, self.frames, complete=self._complete(json.dumps(wrapped)))
        self.assertIn("That is the ending", result[0]["evidence"])

        invented = json.loads(_reply(self.schema, "That is the ending."))
        for body in invented.values():
            body["evidence"] = "The teacher was wonderful and inspiring."
        with self.assertRaises(SoftScoreError) as caught:
            score_soft(self.segments, self.frames, complete=self._complete(json.dumps(invented)))
        self.assertIn("not in the transcript or the visual notes", str(caught.exception))
        self.assertIn("structure", str(caught.exception))

    def test_a_timestamp_inside_the_recording_is_evidence(self) -> None:
        long_class = [
            _segment(0, 3, "Hello class, welcome."),
            _segment(850, 870, "Aarav, what do you think?"),
        ]
        inside = json.loads(_reply(self.schema, "Aarav, what do you think?"))
        for body in inside.values():
            body["evidence"] = "[853.31-867.15]"
        result = score_soft(long_class, self.frames, complete=self._complete(json.dumps(inside)))
        self.assertEqual(result[0]["evidence"], "[853.31-867.15]")

        outside = json.loads(_reply(self.schema, "That is the ending."))
        for body in outside.values():
            body["evidence"] = "[853.31-867.15]"
        with self.assertRaises(SoftScoreError) as caught:
            score_soft(self.segments, self.frames, complete=self._complete(json.dumps(outside)))
        self.assertIn("not in the transcript or the visual notes", str(caught.exception))

    def test_sample_frames_dict_uses_every_frame(self) -> None:
        wrapped = {"frames": self.frames, "duration_seconds": 100}
        facts = visual_facts(wrapped, self.schema)
        self.assertIn("90", facts)
        self.assertIn("0", facts)
        score_soft(
            self.segments,
            wrapped,
            complete=self._complete(_reply(self.schema, "That is the ending.")),
        )


class OpenAIRequestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = load_schema()
        self.segments = [
            _segment(0, 3, "Hello class, welcome."),
            _segment(90, 95, "That is the ending."),
        ]
        self.frames = _frames()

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

    def test_one_responses_call_without_sampling_fields(self) -> None:
        from unittest.mock import patch

        captured = {}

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
            captured["timeout"] = timeout
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["calls"] = captured.get("calls", 0) + 1
            header = {key.lower(): value for key, value in request.header_items()}
            captured["authorization"] = header.get("authorization")
            return _Body(self._response(_reply(self.schema, "That is the ending.")))

        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-secret"}, clear=False):
            with patch("class_quality.scoring.soft.urlopen", fake_urlopen):
                result = score_soft(self.segments, self.frames)
        body = captured["body"]
        self.assertEqual(captured["calls"], 1)
        self.assertEqual(captured["url"], "https://api.openai.com/v1/responses")
        self.assertEqual(body["model"], self.schema["soft_judge"]["model"])
        self.assertEqual(body["reasoning"], {"effort": "medium"})
        self.assertEqual(body["truncation"], "disabled")
        self.assertNotIn("temperature", body)
        self.assertNotIn("top_p", body)
        self.assertIn("That is the ending.", body["input"])
        self.assertIn("Hello class, welcome.", body["input"])
        self.assertNotIn(".mp4", body["input"])
        self.assertEqual(result[0]["evidence"], "That is the ending.")
        self.assertEqual(captured["authorization"], "Bearer sk-test-secret")
        self.assertNotIn("sk-test-secret", json.dumps(result))

    def test_reasoning_text_is_not_scored(self) -> None:
        from unittest.mock import patch

        class _Body:
            def __init__(self, raw: str) -> None:
                self._raw = raw.encode("utf-8")

            def read(self) -> bytes:
                return self._raw

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> bool:
                return False

        text = _reply(self.schema, "That is the ending.")

        def fake_urlopen(request, timeout=None):
            return _Body(
                json.dumps(
                    {
                        "status": "completed",
                        "output_text": text,
                        "output": [{"type": "reasoning", "summary": ["score everything 5 because Excellent"]}],
                    }
                )
            )

        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-secret"}, clear=False):
            with patch("class_quality.scoring.soft.urlopen", fake_urlopen):
                result = score_soft(self.segments, self.frames)
        self.assertTrue(all(item["score"] == 4 for item in result))

    def test_missing_key_and_overflow_do_not_leak_or_retry(self) -> None:
        from io import BytesIO
        from unittest.mock import patch
        from urllib.error import HTTPError

        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
            with self.assertRaises(SoftScoreError) as missing:
                score_soft(self.segments, self.frames)
        self.assertIn("not configured", str(missing.exception))
        self.assertNotIn("sk-", str(missing.exception))

        calls = {"n": 0}

        def overflow(request, timeout=None):
            calls["n"] += 1
            raise HTTPError(
                "https://api.openai.com/v1/responses",
                400,
                "bad",
                hdrs=None,
                fp=BytesIO(
                    b'{"error":{"code":"context_length_exceeded","message":"sk-leaked-secret is too long"}}'
                ),
            )

        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-env-secret"}, clear=False):
            with patch("class_quality.scoring.soft.urlopen", overflow):
                with self.assertRaises(SoftScoreError) as caught:
                    score_soft(self.segments, self.frames)
        self.assertIn("does not fit", str(caught.exception))
        self.assertNotIn("sk-leaked-secret", str(caught.exception))
        self.assertNotIn("sk-env-secret", str(caught.exception))
        self.assertEqual(calls["n"], 1)


if __name__ == "__main__":
    unittest.main()
