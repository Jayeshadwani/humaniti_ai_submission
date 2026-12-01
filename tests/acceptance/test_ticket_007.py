"""Acceptance tests for TICKET-007: Evidence Packaging & Final Output.

Encodes the ticket acceptance criteria. Does not edit implementation or developer tests.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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


class Ticket007AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-007 acceptance criteria."""

    def setUp(self) -> None:
        self.schema = load_schema()
        self.hard, self.soft = _packet(self.schema)
        self.result = package_output(_aggregate(self.schema), self.hard, self.soft)

    def test_output_matches_schema_and_includes_class_total_breakdown(self) -> None:
        """Output matches output_schema; class + total_score + dimension breakdown included."""
        ids = [item["id"] for item in self.schema["dimensions"]]
        required = {"class", "total_score", "dimension_scores", "evidence"}
        self.assertTrue(required.issubset(self.result.keys()))
        self.assertEqual(self.result["class"], "good")
        self.assertEqual(self.result["total_score"], 72)
        self.assertEqual(set(self.result["dimension_scores"]), set(ids))
        self.assertIn("ceiling_applied", self.result)

    def test_at_least_four_to_six_evidence_bullets(self) -> None:
        """At least 4–6 evidence bullets (one per dimension is acceptable)."""
        self.assertGreaterEqual(len(self.result["evidence"]), 4)
        # One per dimension
        ids = [item["id"] for item in self.schema["dimensions"]]
        self.assertEqual([item["dimension"] for item in self.result["evidence"]], ids)

    def test_each_bullet_references_dimension_and_concrete_evidence(self) -> None:
        """Each bullet references a dimension + concrete evidence."""
        for bullet in self.result["evidence"]:
            self.assertEqual(set(bullet.keys()), {"dimension", "observation", "evidence"})
            self.assertTrue(bullet["dimension"])
            self.assertTrue(bullet["observation"].strip())
            self.assertTrue(bullet["evidence"].strip())
        by_id = {item["dimension"]: item for item in self.result["evidence"]}
        self.assertIn("practice at home", by_id["homework"]["evidence"])
        self.assertIn("12s", by_id["homework"]["evidence"])
        self.assertIn("frames", by_id["visual_production"]["evidence"])
        self.assertIn("That is the ending.", by_id["structure"]["evidence"])

    def test_observations_are_specific_not_generic(self) -> None:
        """Observations are specific (not generic “good interaction”)."""
        for bullet in self.result["evidence"]:
            self.assertNotEqual(bullet["observation"].casefold().rstrip("."), "good interaction")

        # Generic observation is replaced with a quote
        hard, soft = _packet(self.schema, structure_observation="good interaction")
        result = package_output(_aggregate(self.schema), hard, soft)
        observation = next(
            item["observation"] for item in result["evidence"] if item["dimension"] == "structure"
        )
        self.assertNotIn("good interaction", observation.casefold())
        self.assertIn("That is the ending.", observation)

    def test_missing_evidence_is_not_invented(self) -> None:
        """Missing hard or soft evidence raises instead of inventing a bullet."""
        with self.assertRaises(OutputError):
            package_output(_aggregate(self.schema), {"homework": self.hard["homework"]}, self.soft)
        soft = [item for item in self.soft if item["dimension"] != "structure"]
        with self.assertRaises(OutputError):
            package_output(_aggregate(self.schema), self.hard, soft)

    def test_ceiling_fact_appears_on_visual_bullet(self) -> None:
        """When the face ceiling applied, the visual bullet carries that fact."""
        result = package_output(
            _aggregate(self.schema, label="good", ceiling=True),
            self.hard,
            self.soft,
        )
        visual = next(item for item in result["evidence"] if item["dimension"] == "visual_production")
        self.assertTrue(result["ceiling_applied"])
        self.assertIn("2 of 5", visual["evidence"])
        self.assertIn("capped at", visual["evidence"])


if __name__ == "__main__":
    unittest.main()
