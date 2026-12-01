"""Acceptance tests for TICKET-002: Audio Extraction + Whisper Transcription.

Encodes the ticket acceptance criteria. Does not edit implementation or developer tests.
"""

from __future__ import annotations

import inspect
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.audio.transcribe import (  # noqa: E402
    TranscriptionError,
    extract_audio,
    transcribe,
)


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-y", *args],
        check=True,
        capture_output=True,
    )


class Ticket002AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-002 acceptance criteria."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.mp4 = root / "sample.mp4"
        cls.webm = root / "sample.webm"
        cls.silent = root / "silent.mp4"
        picture = ["-f", "lavfi", "-i", "color=c=black:s=160x120:r=10:d=1"]
        tone = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
        _ffmpeg(
            [
                *tone,
                *picture,
                "-shortest",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(cls.mp4),
            ]
        )
        _ffmpeg(
            [
                *tone,
                *picture,
                "-shortest",
                "-c:v",
                "libvpx",
                "-c:a",
                "libopus",
                str(cls.webm),
            ]
        )
        _ffmpeg([*picture, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cls.silent)])

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_extract_audio_function_exists_and_returns_path(self) -> None:
        """Criterion: Function extract_audio(video_path) -> audio_path"""
        self.assertTrue(callable(extract_audio))
        sig = inspect.signature(extract_audio)
        self.assertIn("video_path", sig.parameters)
        audio_path = extract_audio(str(self.mp4))
        self.assertIsInstance(audio_path, str)
        self.assertTrue(Path(audio_path).is_file())
        self.assertTrue(audio_path.endswith(".wav"))
        Path(audio_path).unlink(missing_ok=True)

    def test_handles_mp4_and_webm(self) -> None:
        """Criterion: Handles common video formats (mp4, webm)"""
        for video in (self.mp4, self.webm):
            audio_path = extract_audio(str(video))
            self.assertTrue(Path(audio_path).is_file())
            with wave.open(audio_path) as handle:
                self.assertEqual(handle.getnchannels(), 1)
                self.assertEqual(handle.getframerate(), 16000)
                self.assertGreater(handle.getnframes(), 0)
            Path(audio_path).unlink(missing_ok=True)

    def test_graceful_failure_if_no_audio_track(self) -> None:
        """Criterion: Graceful failure if no audio track"""
        with self.assertRaises(TranscriptionError) as ctx:
            extract_audio(str(self.silent))
        self.assertIn("No audio track", str(ctx.exception))

    def test_transcribe_function_exists_and_returns_timestamped_segments(self) -> None:
        """Criterion: Function transcribe(audio_path) -> list of {start, end, text}

        And: Transcript is saved or returned with timestamps.
        """
        self.assertTrue(callable(transcribe))
        sig = inspect.signature(transcribe)
        self.assertIn("audio_path", sig.parameters)

        # Use a short real wav generated above via extract, but mock the model
        # to avoid depending on model download in CI while still checking contract.
        audio_path = extract_audio(str(self.mp4))
        try:
            class FakeSegment:
                def __init__(self, start, end, text):
                    self.start = start
                    self.end = end
                    self.text = text

            class FakeModel:
                def transcribe(self, path, **kwargs):
                    def gen():
                        yield FakeSegment(0.0, 1.0, "Hello class. This is the ending.")
                    return gen(), None

            with mock.patch(
                "class_quality.audio.transcribe._model", return_value=FakeModel()
            ):
                result = transcribe(audio_path)

            self.assertIsInstance(result, list)
            self.assertGreater(len(result), 0)
            for item in result:
                self.assertIsInstance(item, dict)
                self.assertEqual(set(item.keys()), {"start", "end", "text"})
                self.assertIsInstance(item["start"], (int, float))
                self.assertIsInstance(item["end"], (int, float))
                self.assertIsInstance(item["text"], str)
                self.assertGreaterEqual(item["end"], item["start"])
            # Ending is preserved
            self.assertIn("ending", result[-1]["text"])
        finally:
            Path(audio_path).unlink(missing_ok=True)

    def test_transcript_not_dropped_and_local_only(self) -> None:
        """Additional: full transcript returned; model failure is not swallowed."""
        audio_path = extract_audio(str(self.mp4))
        try:
            class FailingModel:
                def transcribe(self, path, **kwargs):
                    raise RuntimeError("model error with sk-secret")

            with mock.patch(
                "class_quality.audio.transcribe._model", return_value=FailingModel()
            ):
                with self.assertRaises(TranscriptionError) as ctx:
                    transcribe(audio_path)
            self.assertEqual(str(ctx.exception), "Local transcription failed")
            self.assertNotIn("sk-secret", str(ctx.exception))
        finally:
            Path(audio_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
