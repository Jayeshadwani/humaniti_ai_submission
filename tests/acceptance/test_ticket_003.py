"""Acceptance tests for TICKET-003: Frame Sampling + Visual Hard Signals.

Encodes the ticket acceptance criteria. Does not edit implementation or developer tests.
"""

from __future__ import annotations

import inspect
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.visual.frames import (  # noqa: E402
    VisualSignalError,
    label_frame,
    load_visual_settings,
    sample_frames,
    sample_timestamps,
    summarize_frames,
)


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-y", *args],
        check=True,
        capture_output=True,
    )


class Ticket003AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-003 acceptance criteria."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.long_mp4 = root / "plain90.mp4"
        _ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "color=c=gray:s=320x240:r=10:d=90",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(cls.long_mp4),
            ]
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_sample_frames_every_schema_interval_across_whole_timeline(self) -> None:
        """Criterion: Sample frames every ~30 seconds (configurable from schema)."""
        self.assertTrue(callable(sample_frames))
        interval, _ = load_visual_settings()
        schema = json.loads((ROOT / "scoring_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(
            interval,
            schema["hard_signal_computation"]["frame_sampling_interval_seconds"],
        )

        result = sample_frames(str(self.long_mp4))
        timestamps = [frame["timestamp"] for frame in result["frames"]]
        expected = sample_timestamps(result["duration_seconds"], interval)
        self.assertEqual(timestamps, expected)
        # Covers the whole timeline, not only the opening
        self.assertGreater(timestamps[-1], result["duration_seconds"] * 0.5)
        self.assertGreaterEqual(len(timestamps), 3)

    def test_each_frame_has_three_yes_no_labels(self) -> None:
        """Criterion: For each frame, determine background_clean, face_visible, lighting_adequate."""
        result = sample_frames(str(self.long_mp4))
        for frame in result["frames"]:
            self.assertEqual(
                set(frame.keys()),
                {"timestamp", "background_clean", "face_visible", "lighting_adequate"},
            )
            self.assertIsInstance(frame["background_clean"], bool)
            self.assertIsInstance(frame["face_visible"], bool)
            self.assertIsInstance(frame["lighting_adequate"], bool)

        # Deterministic on the same pixels
        image = np.full((240, 320, 3), 180, np.uint8)
        self.assertEqual(label_frame(image), label_frame(image))

    def test_majority_percentages_use_inclusive_schema_threshold(self) -> None:
        """Criterion: Compute majority percentages (>= 60% threshold from schema)."""
        _, threshold = load_visual_settings()
        schema = json.loads((ROOT / "scoring_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(
            threshold,
            schema["hard_signal_computation"]["visual_majority_threshold"],
        )

        # Inclusive: exactly the threshold is a majority
        hits = int(round(threshold * 5))
        frames = [
            {
                "background_clean": True,
                "face_visible": True,
                "lighting_adequate": True,
            }
            for _ in range(hits)
        ] + [
            {
                "background_clean": False,
                "face_visible": False,
                "lighting_adequate": False,
            }
            for _ in range(5 - hits)
        ]
        summary = summarize_frames(frames, threshold)
        self.assertGreaterEqual(summary["rates"]["face_visible"], threshold)
        self.assertTrue(summary["majority"]["face_visible"])

        # Empty is not a majority
        empty = summarize_frames([], threshold)
        self.assertEqual(empty["frame_count"], 0)
        self.assertFalse(empty["majority"]["face_visible"])
        self.assertEqual(empty["rates"]["face_visible"], 0.0)

    def test_returns_structured_result_usable_by_hard_scoring(self) -> None:
        """Criterion: Return structured result usable by hard scoring."""
        result = sample_frames(str(self.long_mp4))
        required = {
            "duration_seconds",
            "interval_seconds",
            "majority_threshold",
            "frames",
            "frame_count",
            "rates",
            "majority",
            "vision",
        }
        self.assertTrue(required.issubset(result.keys()))
        self.assertIn("background_clean", result["rates"])
        self.assertIn("face_visible", result["majority"])
        # Does not assign points or a class
        self.assertNotIn("points", result)
        self.assertNotIn("class", result)
        self.assertFalse(result["vision"]["hosted_api"])

    def test_vision_is_local(self) -> None:
        """Criterion: Vision analysis can be local or via permitted multimodal model."""
        result = sample_frames(str(self.long_mp4))
        self.assertEqual(result["vision"]["runtime"], "local")
        self.assertFalse(result["vision"]["hosted_api"])
        self.assertIn("yunet", result["vision"]["name"].lower())

    def test_unreadable_video_raises(self) -> None:
        with self.assertRaises(VisualSignalError):
            sample_frames(str(Path(self.tmp.name) / "missing.mp4"))


if __name__ == "__main__":
    unittest.main()
