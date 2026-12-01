"""TICKET-003 developer tests. Not the acceptance gate. No media is committed."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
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


def _flags(background: bool, face: bool, lighting: bool) -> dict[str, bool]:
    return {
        "background_clean": background,
        "face_visible": face,
        "lighting_adequate": lighting,
    }


def _boundary_counts(threshold: float) -> tuple[int, int]:
    crossing: tuple[int, int] | None = None
    for total in range(1, 51):
        for hits in range(total + 1):
            rate = hits / total
            if rate < threshold or (hits - 1) / total >= threshold:
                continue
            if crossing is None:
                crossing = (hits, total)
            if rate == threshold:
                return hits, total
    if crossing is None:
        raise AssertionError("no majority boundary for threshold")
    return crossing


class TimestampAndMajorityTest(unittest.TestCase):
    def test_grid_covers_the_whole_timeline(self) -> None:
        times = sample_timestamps(600, 30)
        self.assertEqual(times[0], 0.0)
        self.assertEqual(times[-1], 570.0)
        self.assertEqual(len(times), 20)
        self.assertEqual(times, [float(t) for t in range(0, 600, 30)])

    def test_short_clip_still_has_an_opening_frame(self) -> None:
        self.assertEqual(sample_timestamps(25, 30), [0.0])
        self.assertEqual(sample_timestamps(0, 30), [])

    def test_majority_is_inclusive_and_empty_is_not_a_majority(self) -> None:
        _, threshold = load_visual_settings()
        hits, total = _boundary_counts(threshold)
        at_threshold = summarize_frames(
            [_flags(True, True, True) for _ in range(hits)]
            + [_flags(False, False, False) for _ in range(total - hits)],
            threshold,
        )
        self.assertEqual(at_threshold["rates"]["face_visible"], threshold)
        self.assertTrue(at_threshold["majority"]["face_visible"])
        under = summarize_frames(
            [_flags(True, True, True) for _ in range(hits - 1)]
            + [_flags(False, False, False) for _ in range(total - (hits - 1))],
            threshold,
        )
        self.assertLess(under["rates"]["face_visible"], threshold)
        self.assertFalse(under["majority"]["face_visible"])
        empty = summarize_frames([], threshold)
        self.assertEqual(empty["frame_count"], 0)
        self.assertFalse(empty["majority"]["face_visible"])
        self.assertEqual(empty["rates"]["face_visible"], 0.0)

    def test_settings_come_from_the_schema_file(self) -> None:
        data = json.loads((ROOT / "scoring_schema.json").read_text(encoding="utf-8"))
        block = data["hard_signal_computation"]
        interval, threshold = load_visual_settings()
        self.assertEqual(interval, block["frame_sampling_interval_seconds"])
        self.assertEqual(threshold, block["visual_majority_threshold"])


class LabelTest(unittest.TestCase):
    def test_plain_frame_is_deterministic_and_has_no_face(self) -> None:
        image = np.full((240, 320, 3), 180, np.uint8)
        first = label_frame(image)
        second = label_frame(image)
        self.assertEqual(first, second)
        self.assertTrue(first["background_clean"])
        self.assertFalse(first["face_visible"])
        self.assertFalse(first["lighting_adequate"])

    def test_noisy_border_is_not_a_clean_background(self) -> None:
        noise = np.random.default_rng(0).integers(0, 255, (240, 320, 3), dtype=np.uint8)
        self.assertFalse(label_frame(noise)["background_clean"])
        self.assertEqual(label_frame(noise), label_frame(noise))


class SampleVideoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.long_mp4 = root / "plain90.mp4"
        cls.corrupt = root / "corrupt.mp4"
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
        cls.corrupt.write_bytes(b"not a video")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_samples_schema_interval_across_the_file(self) -> None:
        result = sample_frames(str(self.long_mp4))
        interval, threshold = load_visual_settings()
        expected = sample_timestamps(result["duration_seconds"], interval)
        self.assertEqual(result["interval_seconds"], interval)
        self.assertEqual(result["majority_threshold"], threshold)
        self.assertEqual([frame["timestamp"] for frame in result["frames"]], expected)
        self.assertGreater(expected[-1], result["duration_seconds"] * 0.5)
        self.assertGreaterEqual(len(expected), 3)
        for frame in result["frames"]:
            self.assertEqual(
                set(frame),
                {"timestamp", "background_clean", "face_visible", "lighting_adequate"},
            )
        self.assertTrue(result["majority"]["background_clean"])
        self.assertFalse(result["majority"]["face_visible"])
        self.assertFalse(result["vision"]["hosted_api"])
        self.assertNotIn("points", result)
        again = sample_frames(str(self.long_mp4))
        self.assertEqual(result["frames"], again["frames"])

    def test_unreadable_video_is_an_error(self) -> None:
        with self.assertRaises(VisualSignalError):
            sample_frames(str(self.corrupt))
        with self.assertRaises(VisualSignalError):
            sample_frames(str(Path(self.tmp.name) / "missing.mp4"))


if __name__ == "__main__":
    unittest.main()
