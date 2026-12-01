"""TICKET-007 developer tests. Not the acceptance gate."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.output import OutputError, package_output  # noqa: E402
from class_quality.schema import load_schema  # noqa: E402


def _aggregate(schema: dict, label: str = "good", ceiling: bool = False) -> dict:
    scores = {item["id"]: 0 for item in schema["dimensions"]}
    scores["homework"] = 12
    return {
        "class": label,
        "total_score": 72,
        "dimension_scores": scores,
        "ceiling_applied": ceiling,
        "evidence": "face_visible was true on 2 of 5 frames. The class is capped at good.",
    }


def _packet(schema: dict, structure_observation: str = "The opening welcomed the class and the close summarised the work."):
    hard = {
        "homework": '"Please practice at home tonight" at 12s includes "practice at home".',
        "visual_production": (
            "2 of 3 signals met the majority threshold. "
            "background_clean was true on 4 of 5 frames at 0, 30, 60, 90."
        ),
    }
    soft = []
    for dimension in schema["dimensions"]:
        if dimension.get("type") != "soft":
            continue
        observation = structure_observation if dimension["id"] == "structure" else (
            f'{dimension["id"]} rested on a line from the transcript.'
        )
        evidence = "That is the ending." if dimension["id"] != "supporting_materials" else (
            "background_clean was true on 4 of 5 frames at 0, 30, 60, 90"
        )
        soft.append(
            {
                "dimension": dimension["id"],
                "score": 4,
                "points": dimension["scoring_map"]["4"],
                "observation": observation,
                "evidence": evidence,
            }
        )
    return hard, soft


class PackageOutputTest(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = load_schema()
        self.hard, self.soft = _packet(self.schema)
        self.result = package_output(_aggregate(self.schema), self.hard, self.soft)

    def test_matches_the_output_schema(self) -> None:
        ids = [item["id"] for item in self.schema["dimensions"]]
        self.assertEqual(set(self.result), {"class", "total_score", "dimension_scores", "ceiling_applied", "evidence"})
        self.assertEqual(self.result["class"], "good")
        self.assertEqual(self.result["total_score"], 72)
        self.assertEqual(list(self.result["dimension_scores"]), ids)
        self.assertGreaterEqual(len(self.result["evidence"]), 4)
        self.assertEqual([item["dimension"] for item in self.result["evidence"]], ids)
        for bullet in self.result["evidence"]:
            self.assertEqual(set(bullet), {"dimension", "observation", "evidence"})
            self.assertTrue(bullet["observation"].strip())
            self.assertTrue(bullet["evidence"].strip())
            self.assertNotEqual(bullet["observation"].casefold().rstrip("."), "good interaction")

    def test_pulls_hard_quotes_and_soft_quotes(self) -> None:
        by_id = {item["dimension"]: item for item in self.result["evidence"]}
        self.assertIn("practice at home", by_id["homework"]["evidence"])
        self.assertIn("12s", by_id["homework"]["evidence"])
        self.assertIn("4 of 5 frames", by_id["visual_production"]["evidence"])
        self.assertIn("That is the ending.", by_id["structure"]["evidence"])
        self.assertIn("welcomed the class", by_id["structure"]["observation"])
        hard_ids = {item["id"] for item in self.schema["dimensions"] if item["type"] == "hard"}
        soft_ids = {item["id"] for item in self.schema["dimensions"] if item["type"] == "soft"}
        packed = {item["dimension"] for item in self.result["evidence"]}
        self.assertTrue(hard_ids <= packed)
        self.assertTrue(soft_ids <= packed)

    def test_generic_observation_is_replaced_with_the_quote(self) -> None:
        hard, soft = _packet(self.schema, structure_observation="good interaction")
        result = package_output(_aggregate(self.schema), hard, soft)
        observation = next(item["observation"] for item in result["evidence"] if item["dimension"] == "structure")
        self.assertNotIn("good interaction", observation.casefold())
        self.assertIn("That is the ending.", observation)

    def test_ceiling_fact_is_kept_on_the_visual_bullet(self) -> None:
        result = package_output(
            _aggregate(self.schema, label="good", ceiling=True),
            self.hard,
            self.soft,
        )
        visual = next(item for item in result["evidence"] if item["dimension"] == "visual_production")
        self.assertTrue(result["ceiling_applied"])
        self.assertIn("2 of 5 frames", visual["evidence"])
        self.assertIn("capped at good", visual["evidence"])

    def test_missing_evidence_is_not_invented(self) -> None:
        with self.assertRaises(OutputError):
            package_output(_aggregate(self.schema), {"homework": self.hard["homework"]}, self.soft)
        soft = [item for item in self.soft if item["dimension"] != "structure"]
        with self.assertRaises(OutputError):
            package_output(_aggregate(self.schema), self.hard, soft)


if __name__ == "__main__":
    unittest.main()
