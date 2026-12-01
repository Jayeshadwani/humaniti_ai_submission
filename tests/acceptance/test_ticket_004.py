"""Acceptance tests for TICKET-004: Hard Signal Scoring Engine.

Encodes the ticket acceptance criteria and the scoring rules from AGENT.md / RULES.md.
Does not edit implementation or developer tests.
"""

from __future__ import annotations

import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import load_schema  # noqa: E402
from class_quality.scoring.hard import hard_evidence, score_hard  # noqa: E402


def _segment(start: float, end: float, text: str) -> dict:
    return {"start": start, "end": end, "text": text}


def _frame(timestamp: float, bg: bool, face: bool, light: bool) -> dict:
    return {
        "timestamp": timestamp,
        "background_clean": bg,
        "face_visible": face,
        "lighting_adequate": light,
    }


class Ticket004AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-004 acceptance criteria."""

    def setUp(self) -> None:
        self.schema = load_schema()
        self.hw_true = next(
            d["scoring"]["true"] for d in self.schema["dimensions"] if d["id"] == "homework"
        )
        self.hw_false = next(
            d["scoring"]["false"] for d in self.schema["dimensions"] if d["id"] == "homework"
        )
        self.visual_scoring = next(
            d["scoring"] for d in self.schema["dimensions"] if d["id"] == "visual_production"
        )
        self.threshold = self.schema["hard_signal_computation"]["visual_majority_threshold"]

    def test_loads_weights_rules_thresholds_from_schema(self) -> None:
        """Criterion: Load weights, rules, and thresholds from scoring_schema.json."""
        self.assertTrue(callable(score_hard))
        # Changing a schema value changes the score (no hardcoding)
        changed = load_schema()
        for d in changed["dimensions"]:
            if d["id"] == "homework":
                d["scoring"]["true"] = 3
                d["weight"] = 3
            elif d["id"] == "structure":
                d["weight"] = 24  # keep sum 100
        segments = [_segment(1, 2, "practice at home")]
        scores = score_hard(segments, [], 600, schema=changed)
        self.assertEqual(scores["homework"], 3)

    def test_phrase_anywhere_counts(self) -> None:
        """Criterion: a phrase in homework_phrases_anywhere counts anywhere."""
        duration = 2000
        # Early in the class
        segments = [_segment(10, 15, "Please complete this by tomorrow")]
        scores = score_hard(segments, [], duration)
        self.assertEqual(scores["homework"], self.hw_true)
        evidence = hard_evidence(segments, [], duration)["homework"]
        self.assertIn("complete this", evidence.lower())
        self.assertIn("10", evidence)  # timestamp cited

    def test_single_word_only_in_close(self) -> None:
        """Criterion: a word in homework_single_words_in_close_only counts only in the close."""
        # Close is longer of final 20% and final 180s
        duration = 2000  # 20% = 400 > 180, so close starts at 1600
        early = [_segment(100, 110, "Your homework is due soon")]
        self.assertEqual(score_hard(early, [], duration)["homework"], self.hw_false)

        late = [_segment(1700, 1710, "Your homework is due soon")]
        self.assertEqual(score_hard(late, [], duration)["homework"], self.hw_true)
        evidence = hard_evidence(late, [], duration)["homework"]
        self.assertIn("homework", evidence.lower())

        # For short class where 180s is longer
        short = 600  # 20% = 120 < 180, close starts at 420
        outside = [_segment(300, 310, "Do the hw now")]
        self.assertEqual(score_hard(outside, [], short)["homework"], self.hw_false)
        inside = [_segment(450, 460, "Do the hw now")]
        self.assertEqual(score_hard(inside, [], short)["homework"], self.hw_true)

    def test_show_is_not_hw(self) -> None:
        """Criterion: \"show\" does not count as \"hw\"."""
        duration = 600
        segments = [_segment(500, 510, "Please show your work on the board")]
        scores = score_hard(segments, [], duration)
        self.assertEqual(scores["homework"], self.hw_false)
        evidence = hard_evidence(segments, [], duration)["homework"]
        self.assertNotIn('"hw"', evidence)

    def test_visual_bands_3_2_1_0(self) -> None:
        """Criterion: Visual production maps majority counts to points (15/10/5/0)."""
        # Inclusive 60%: 3 of 5 = 0.6 is majority
        # All three majority
        frames_all = [
            _frame(i * 30, True, True, True) for i in range(5)
        ]
        scores_all = score_hard([], frames_all, 600)
        self.assertEqual(scores_all["visual_production"], self.visual_scoring["all_three_majority"])

        # Two majority (face and lighting only)
        frames_two = [
            _frame(i * 30, False, True, True) for i in range(5)
        ]
        scores_two = score_hard([], frames_two, 600)
        self.assertEqual(scores_two["visual_production"], self.visual_scoring["two_majority"])

        # One majority
        frames_one = [
            _frame(i * 30, False, True, False) for i in range(5)
        ]
        scores_one = score_hard([], frames_one, 600)
        self.assertEqual(scores_one["visual_production"], self.visual_scoring["one_majority"])

        # None
        frames_none = [
            _frame(i * 30, False, False, False) for i in range(5)
        ]
        scores_none = score_hard([], frames_none, 600)
        self.assertEqual(scores_none["visual_production"], self.visual_scoring["none"])

        # Exactly 60% is majority (inclusive)
        frames_exact = [
            _frame(0, True, True, True),
            _frame(30, True, True, True),
            _frame(60, True, True, True),
            _frame(90, False, False, False),
            _frame(120, False, False, False),
        ]
        scores_exact = score_hard([], frames_exact, 600)
        self.assertEqual(
            scores_exact["visual_production"], self.visual_scoring["all_three_majority"]
        )

        # Empty frames is none
        scores_empty = score_hard([], [], 600)
        self.assertEqual(scores_empty["visual_production"], self.visual_scoring["none"])

    def test_returns_only_hard_dimensions(self) -> None:
        """Criterion: Return {dimension_id: score} for hard dimensions only."""
        scores = score_hard([], [], 600)
        self.assertEqual(set(scores.keys()), {"homework", "visual_production"})
        self.assertNotIn("structure", scores)
        self.assertNotIn("individual_interaction", scores)

    def test_pure_functions_no_side_effects(self) -> None:
        """Criterion: Unit-testable pure functions (no side effects)."""
        sig = inspect.signature(score_hard)
        self.assertIn("segments", sig.parameters)
        self.assertIn("frames", sig.parameters)
        self.assertIn("duration_seconds", sig.parameters)
        # Calling twice with same inputs yields same result
        segments = [_segment(1, 2, "task for next time")]
        a = score_hard(segments, [], 100)
        b = score_hard(segments, [], 100)
        self.assertEqual(a, b)

    def test_evidence_cites_quote_or_timestamp_or_visual_fact(self) -> None:
        """Every observation must cite a quote, timestamp, or visual fact."""
        segments = [_segment(10, 15, "practice at home")]
        frames = [_frame(0, True, True, True), _frame(30, True, True, True)]
        evidence = hard_evidence(segments, frames, 100)
        self.assertIn("practice at home", evidence["homework"].lower())
        self.assertIn("10", evidence["homework"])
        self.assertIn("frames", evidence["visual_production"].lower())
        self.assertIn("0", evidence["visual_production"])


if __name__ == "__main__":
    unittest.main()
