"""TICKET-004 developer tests. Not the acceptance gate."""

from __future__ import annotations

import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.schema import SchemaError, load_schema  # noqa: E402
from class_quality.scoring.hard import hard_evidence, score_hard  # noqa: E402


def _close_start(duration: float, schema: dict) -> float:
    text = schema["hard_signal_computation"]["close_window"]
    percent = float(re.search(r"(\d+(?:\.\d+)?)\s+percent", text).group(1))
    seconds = float(re.search(r"(\d+(?:\.\d+)?)\s+seconds", text).group(1))
    window = max(duration * percent / 100.0, seconds)
    return max(0.0, duration - window)


def _segment(start: float, end: float, text: str) -> dict:
    return {"start": start, "end": end, "text": text}


def _frames(schema: dict, pattern: dict[str, list[bool]]) -> list[dict]:
    signal_ids = next(
        item["sub_signals"] for item in schema["dimensions"] if item["id"] == "visual_production"
    )
    ids = [item["id"] for item in signal_ids]
    length = len(next(iter(pattern.values())))
    rows = []
    for index in range(length):
        row = {"timestamp": index * schema["hard_signal_computation"]["frame_sampling_interval_seconds"]}
        for signal in ids:
            row[signal] = pattern[signal][index]
        rows.append(row)
    return rows


def _points(schema: dict, dimension_id: str, key: str):
    dimension = next(item for item in schema["dimensions"] if item["id"] == dimension_id)
    return dimension["scoring"][key]


class HomeworkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = load_schema()

    def test_phrase_counts_anywhere(self) -> None:
        duration = 2000
        segments = [_segment(5, 8, "Please practice at home tonight")]
        scores = score_hard(segments, [], duration)
        self.assertEqual(scores["homework"], _points(self.schema, "homework", "true"))
        self.assertIn("practice at home", hard_evidence(segments, [], duration)["homework"])
        self.assertNotIn("structure", scores)

    def test_single_word_counts_only_in_the_longer_close(self) -> None:
        text = self.schema["hard_signal_computation"]["close_window"]
        percent = float(re.search(r"(\d+(?:\.\d+)?)\s+percent", text).group(1))
        seconds = float(re.search(r"(\d+(?:\.\d+)?)\s+seconds", text).group(1))
        false_points = _points(self.schema, "homework", "false")
        true_points = _points(self.schema, "homework", "true")

        # Percent window is longer than the fixed seconds.
        duration = 2000
        self.assertGreater(duration * percent / 100.0, seconds)
        close_at = _close_start(duration, self.schema)
        early = [_segment(5, 8, "The homework is tomorrow")]
        self.assertEqual(score_hard(early, [], duration)["homework"], false_points)
        late = [_segment(close_at + 5, close_at + 8, "The homework is tomorrow")]
        self.assertEqual(score_hard(late, [], duration)["homework"], true_points)

        # Fixed seconds are longer than the percent window.
        short = 600
        self.assertLess(short * percent / 100.0, seconds)
        short_close = _close_start(short, self.schema)
        inside = [_segment(short_close + 5, short_close + 8, "Your hw is ready")]
        outside = [_segment(short_close - 30, short_close - 25, "Your hw is ready")]
        self.assertEqual(score_hard(inside, [], short)["homework"], true_points)
        self.assertEqual(score_hard(outside, [], short)["homework"], false_points)

    def test_show_is_not_hw(self) -> None:
        duration = 600
        close_at = _close_start(duration, self.schema)
        segments = [_segment(close_at + 1, close_at + 4, "Please show your work")]
        self.assertEqual(score_hard(segments, [], duration)["homework"], _points(self.schema, "homework", "false"))
        evidence = hard_evidence(segments, [], duration)["homework"]
        self.assertNotIn('"hw"', evidence)

    def test_empty_transcript_scores_false_and_says_so(self) -> None:
        scores = score_hard([], [], 600)
        self.assertEqual(scores["homework"], _points(self.schema, "homework", "false"))
        self.assertIn("transcript was empty", hard_evidence([], [], 600)["homework"].lower())

    def test_points_come_from_the_schema(self) -> None:
        changed = copy.deepcopy(self.schema)
        for dimension in changed["dimensions"]:
            if dimension["id"] == "homework":
                dimension["scoring"]["true"] = 7
                dimension["weight"] = 7
            if dimension["id"] == "structure":
                dimension["weight"] = 20
        segments = [_segment(1, 2, "complete this tonight")]
        self.assertEqual(score_hard(segments, [], 600, schema=changed)["homework"], 7)


class VisualTest(unittest.TestCase):
    def setUp(self) -> None:
        self.schema = load_schema()
        self.ids = [
            item["id"]
            for item in next(
                dimension["sub_signals"]
                for dimension in self.schema["dimensions"]
                if dimension["id"] == "visual_production"
            )
        ]
        self.threshold = self.schema["hard_signal_computation"]["visual_majority_threshold"]

    def _pattern(self, hits_by_signal: dict[str, int], total: int = 5) -> list[dict]:
        pattern = {}
        for signal in self.ids:
            hits = hits_by_signal.get(signal, 0)
            pattern[signal] = [True] * hits + [False] * (total - hits)
        return _frames(self.schema, pattern)

    def test_bands_follow_the_schema(self) -> None:
        duration = 600
        total = 5
        hits_at_threshold = int(round(self.threshold * total))
        self.assertEqual(hits_at_threshold / total, self.threshold)
        bands = {
            "none": {},
            "one_majority": {self.ids[0]: hits_at_threshold},
            "two_majority": {self.ids[0]: hits_at_threshold, self.ids[1]: hits_at_threshold},
            "all_three_majority": {signal: total for signal in self.ids},
        }
        for band, hits in bands.items():
            frames = self._pattern({signal: 0 for signal in self.ids}, total)
            for signal, count in hits.items():
                for frame in frames[-count:]:
                    frame[signal] = True
            scores = score_hard([], frames, duration)
            self.assertEqual(scores["visual_production"], _points(self.schema, "visual_production", band))
            self.assertEqual(set(scores), {item["id"] for item in self.schema["dimensions"] if item["type"] == "hard"})
        under = self._pattern({self.ids[0]: hits_at_threshold - 1}, total)
        self.assertEqual(
            score_hard([], under, duration)["visual_production"],
            _points(self.schema, "visual_production", "none"),
        )

    def test_no_frames_are_not_a_majority(self) -> None:
        self.assertEqual(
            score_hard([], [], 600)["visual_production"],
            _points(self.schema, "visual_production", "none"),
        )
        self.assertIn("No frames", hard_evidence([], [], 600)["visual_production"])

    def test_visual_points_come_from_the_schema(self) -> None:
        changed = copy.deepcopy(self.schema)
        for dimension in changed["dimensions"]:
            if dimension["id"] == "visual_production":
                dimension["scoring"]["all_three_majority"] = 9
                dimension["weight"] = 9
            if dimension["id"] == "structure":
                dimension["weight"] = 21
        frames = self._pattern({signal: 5 for signal in self.ids})
        self.assertEqual(score_hard([], frames, 600, schema=changed)["visual_production"], 9)

    def test_evidence_cites_frame_timestamps(self) -> None:
        frames = self._pattern({self.ids[0]: 5})
        text = hard_evidence([], frames, 600)["visual_production"]
        self.assertIn(self.ids[0], text)
        self.assertIn(str(frames[-1]["timestamp"]), text)


class SchemaGuardTest(unittest.TestCase):
    def test_weights_must_sum_to_total_scale(self) -> None:
        changed = copy.deepcopy(load_schema())
        changed["dimensions"][0]["weight"] = 1
        with self.assertRaises(SchemaError):
            score_hard([], [], 600, schema=changed)

    def test_missing_class_key_is_refused(self) -> None:
        changed = copy.deepcopy(load_schema())
        del changed["class_thresholds"]["poor"]
        with self.assertRaises(SchemaError):
            score_hard([], [], 600, schema=changed)


if __name__ == "__main__":
    unittest.main()
