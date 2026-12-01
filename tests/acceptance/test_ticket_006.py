"""Acceptance tests for TICKET-006: Score Aggregation + Class Mapping.

Encodes the ticket acceptance criteria and the required boundary / face-ceiling
cases from AGENT.md and RULES.md. Does not edit implementation or developer tests.
"""

from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import load_schema  # noqa: E402
from class_quality.scoring.aggregate import aggregate  # noqa: E402


def _ids(schema: dict) -> list[str]:
    return [item["id"] for item in schema["dimensions"]]


def _scores(schema: dict, total) -> dict:
    scores = {key: 0 for key in _ids(schema)}
    scores[_ids(schema)[0]] = total
    return scores


def _frames(face: list[bool]) -> list[dict]:
    return [
        {
            "timestamp": index,
            "background_clean": True,
            "face_visible": value,
            "lighting_adequate": True,
        }
        for index, value in enumerate(face)
    ]


class Ticket006AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-006 acceptance criteria."""

    def setUp(self) -> None:
        self.schema = load_schema()
        # Face majority: 3/5 = 0.6 (inclusive)
        self.majority = _frames([True, True, True, False, False])
        # Face below: 2/5 = 0.4
        self.below = _frames([True, True, False, False, False])

    def test_boundaries_half_up_then_cutoffs(self) -> None:
        """Round half-up to two decimals, then apply class_thresholds.

        Covers 80, 79.99, 65, 64.99, 45, 44.99.
        """
        cases = [
            (80, "excellent"),
            (79.99, "good"),
            (65, "good"),
            (64.99, "average"),
            (45, "average"),
            (44.99, "poor"),
        ]
        for total, expected in cases:
            with self.subTest(total=total):
                result = aggregate(_scores(self.schema, total), self.majority)
                self.assertEqual(result["class"], expected)
                self.assertEqual(Decimal(str(result["total_score"])), Decimal(str(total)))
                self.assertFalse(result["ceiling_applied"])

    def test_half_up_rounding_before_cutoff(self) -> None:
        """79.995 rounds half-up to 80.00 (Excellent); 79.994 stays 79.99 (Good)."""
        up = aggregate(_scores(self.schema, Decimal("79.995")), self.majority)
        down = aggregate(_scores(self.schema, Decimal("79.994")), self.majority)
        self.assertEqual(Decimal(str(up["total_score"])), Decimal("80.00"))
        self.assertEqual(up["class"], "excellent")
        self.assertEqual(Decimal(str(down["total_score"])), Decimal("79.99"))
        self.assertEqual(down["class"], "good")

    def test_face_below_60_caps_excellent_at_good(self) -> None:
        """A total of at least 80 with face visibility under 60% must be Good, not Excellent."""
        # 90 with face 2/5 (40%) is capped at Good
        capped = aggregate(_scores(self.schema, 90), self.below)
        self.assertEqual(capped["class"], "good")
        self.assertTrue(capped["ceiling_applied"])
        self.assertIn("face_visible", capped["evidence"])
        self.assertIn("2 of 5", capped["evidence"])
        self.assertIn("capped at", capped["evidence"])

        # Exactly 60% is a majority (inclusive) — not capped
        exact = aggregate(_scores(self.schema, 90), self.majority)
        self.assertEqual(exact["class"], "excellent")
        self.assertFalse(exact["ceiling_applied"])

        # No frames is not a majority — but only caps if it would be excellent
        no_frames_excellent = aggregate(_scores(self.schema, 90), [])
        self.assertEqual(no_frames_excellent["class"], "good")
        self.assertTrue(no_frames_excellent["ceiling_applied"])
        self.assertIn("No frames", no_frames_excellent["evidence"])

        # Total already below excellent is not lowered
        still_good = aggregate(_scores(self.schema, 65), [])
        self.assertEqual(still_good["class"], "good")
        self.assertFalse(still_good["ceiling_applied"])

    def test_ordinal_ranking_when_ceiling_does_not_apply(self) -> None:
        """Excellent > Good > Average > Poor when face is a majority."""
        order = ("excellent", "good", "average", "poor")
        totals = [90, 70, 50, 30]
        classes = []
        for total in totals:
            result = aggregate(_scores(self.schema, total), self.majority)
            classes.append(result["class"])
            self.assertFalse(result["ceiling_applied"])
        ranks = [order.index(label) for label in classes]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(classes, ["excellent", "good", "average", "poor"])

    def test_returns_full_breakdown(self) -> None:
        """Return total_score, class, dimension_scores, and whether the ceiling applied."""
        result = aggregate(_scores(self.schema, 80), self.majority)
        self.assertIn("total_score", result)
        self.assertIn("class", result)
        self.assertIn("dimension_scores", result)
        self.assertIn("ceiling_applied", result)
        self.assertEqual(set(result["dimension_scores"]), set(_ids(self.schema)))
        self.assertIn("evidence", result)

    def test_class_comes_only_from_cutoff_and_ceiling(self) -> None:
        """The class is this result, not a label from the model."""
        result = aggregate(_scores(self.schema, 44.99), self.majority)
        self.assertEqual(result["class"], "poor")
        self.assertNotIn("model_class", result)

    def test_evidence_cites_visual_fact(self) -> None:
        """Evidence cites a visual fact (frame counts or no frames)."""
        result = aggregate(_scores(self.schema, 80), self.majority)
        self.assertIn("face_visible", result["evidence"])
        self.assertIn("3 of 5", result["evidence"])


if __name__ == "__main__":
    unittest.main()
