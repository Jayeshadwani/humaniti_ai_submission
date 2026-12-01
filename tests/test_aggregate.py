"""TICKET-006 developer tests. Not the acceptance gate."""

from __future__ import annotations

import copy
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import SchemaError, load_schema  # noqa: E402
from class_quality.scoring.aggregate import AggregateError, aggregate  # noqa: E402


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


def _total(result: dict) -> Decimal:
    return Decimal(str(result["total_score"]))


class AggregateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = load_schema()
        self.face = str(self.schema["class_constraints"]["face_signal"])
        self.majority = _frames([True, True, True, False, False])
        self.below = _frames([True, True, False, False, False])

    def test_cutoffs_follow_the_schema_and_keep_rank_order(self) -> None:
        expected = (
            (80, "excellent"),
            (79.99, "good"),
            (65, "good"),
            (64.99, "average"),
            (45, "average"),
            (44.99, "poor"),
        )
        classes = []
        for total, label in expected:
            result = aggregate(_scores(self.schema, total), self.majority)
            self.assertEqual(result["class"], label)
            self.assertEqual(_total(result), Decimal(str(total)))
            self.assertFalse(result["ceiling_applied"])
            self.assertEqual(set(result["dimension_scores"]), set(_ids(self.schema)))
            classes.append(label)
        order = ("excellent", "good", "average", "poor")
        ranks = [order.index(label) for label in classes]
        self.assertEqual(ranks, sorted(ranks))

    def test_half_up_then_cutoff(self) -> None:
        up = aggregate(_scores(self.schema, Decimal("79.995")), self.majority)
        down = aggregate(_scores(self.schema, Decimal("79.994")), self.majority)
        self.assertEqual(_total(up), Decimal("80.00"))
        self.assertEqual(up["class"], "excellent")
        self.assertEqual(_total(down), Decimal("79.99"))
        self.assertEqual(down["class"], "good")

    def test_face_below_majority_caps_excellent_only(self) -> None:
        capped = aggregate(_scores(self.schema, 90), self.below)
        self.assertEqual(capped["class"], self.schema["class_constraints"]["if_face_not_majority"])
        self.assertTrue(capped["ceiling_applied"])
        self.assertIn(self.face, capped["evidence"])
        self.assertIn("2 of 5", capped["evidence"])
        still_good = aggregate(_scores(self.schema, 65), [])
        self.assertEqual(still_good["class"], "good")
        self.assertFalse(still_good["ceiling_applied"])
        self.assertIn("No frames", still_good["evidence"])
        exact = aggregate(_scores(self.schema, 90), self.majority)
        self.assertEqual(exact["class"], "excellent")
        self.assertFalse(exact["ceiling_applied"])

    def test_numbers_come_from_the_schema(self) -> None:
        changed = copy.deepcopy(self.schema)
        changed["class_thresholds"]["excellent"]["min"] = 70
        result = aggregate(_scores(changed, 70), self.majority, schema=changed)
        self.assertEqual(result["class"], "excellent")
        changed["hard_signal_computation"]["visual_majority_threshold"] = 0.8
        capped = aggregate(_scores(changed, 90), self.majority, schema=changed)
        self.assertEqual(capped["class"], "good")
        self.assertTrue(capped["ceiling_applied"])

    def test_unordered_thresholds_and_bad_scores_are_refused(self) -> None:
        changed = copy.deepcopy(self.schema)
        changed["class_thresholds"]["excellent"]["min"] = 10
        with self.assertRaises(SchemaError):
            aggregate(_scores(changed, 90), self.majority, schema=changed)
        with self.assertRaises(AggregateError):
            aggregate({"homework": 80}, self.majority)

    def test_model_class_is_not_an_input(self) -> None:
        result = aggregate(_scores(self.schema, 44.99), self.majority)
        self.assertEqual(result["class"], "poor")
        self.assertNotIn("model_class", result)


if __name__ == "__main__":
    unittest.main()
