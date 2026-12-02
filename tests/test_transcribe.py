"""TICKET-002: local extract and timestamped transcript. No media is committed."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from class_quality.audio.transcribe import (  # noqa: E402
    TranscriptionError,
    extract_audio,
    transcribe,
)


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", *args], check=True, capture_output=True)


def _wav_info(path: str) -> tuple[int, int, int]:
    with wave.open(path) as handle:
        return handle.getnchannels(), handle.getframerate(), handle.getnframes()


class ExtractAudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.mp4 = root / "tone.mp4"
        cls.webm = root / "tone.webm"
        cls.silent = root / "silent.mp4"
        cls.corrupt = root / "corrupt.mp4"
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
        cls.corrupt.write_bytes(b"not a video")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_mp4_and_webm_extract_to_16k_mono_wav(self) -> None:
        for path in (self.mp4, self.webm):
            audio_path = extract_audio(str(path))
            self.assertTrue(audio_path.endswith(".wav"))
            self.assertTrue(Path(audio_path).is_file())
            channels, rate, frames = _wav_info(audio_path)
            self.assertEqual(channels, 1)
            self.assertEqual(rate, 16000)
            self.assertGreater(frames, 0)
            Path(audio_path).unlink(missing_ok=True)

    def test_no_audio_track_is_a_clear_error(self) -> None:
        with self.assertRaises(TranscriptionError) as caught:
            extract_audio(str(self.silent))
        self.assertEqual(str(caught.exception), "No audio track")

    def test_unreadable_video_is_a_clear_error(self) -> None:
        with self.assertRaises(TranscriptionError) as caught:
            extract_audio(str(self.corrupt))
        self.assertEqual(str(caught.exception), "Cannot read video")

    def test_missing_file_is_a_clear_error(self) -> None:
        with self.assertRaises(TranscriptionError) as caught:
            extract_audio(str(Path(self.tmp.name) / "missing.mp4"))
        self.assertEqual(str(caught.exception), "Cannot read video")

    def test_missing_ffmpeg_is_a_clear_error(self) -> None:
        with mock.patch(
            "class_quality.audio.transcribe.subprocess.run",
            side_effect=FileNotFoundError,
        ):
            with self.assertRaises(TranscriptionError) as caught:
                extract_audio(str(self.mp4))
        self.assertIn("ffmpeg", str(caught.exception))


class _Segment:
    def __init__(self, start: float, end: float, text: str) -> None:
        self.start = start
        self.end = end
        self.text = text


class _ScriptedModel:
    def __init__(self, segments: list[_Segment], error: Exception | None = None) -> None:
        self.segments = segments
        self.error = error
        self.kwargs: dict = {}

    def transcribe(self, audio: str, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error

        def generate():
            yield from self.segments

        return generate(), object()


class TranscribeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.audio = str(Path(self.tmp.name) / "clip.wav")
        with wave.open(self.audio, "w") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(b"\x00\x00" * 16000)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_returns_timestamped_segments_and_keeps_the_ending(self) -> None:
        long_text = ("Please practice at home tonight. " * 30).strip()
        model = _ScriptedModel(
            [
                _Segment(0.0, 2.5, "  Hello class.  "),
                _Segment(2.5, 19.0, long_text),
            ]
        )
        with mock.patch("class_quality.audio.transcribe._model", return_value=model):
            rows = transcribe(self.audio)

        self.assertTrue(rows)
        self.assertEqual(rows[0], {"start": 0.0, "end": 2.5, "text": "Hello class."})
        self.assertEqual(rows[-1]["end"], 19.0)
        self.assertTrue(str(rows[-1]["text"]).endswith("tonight."))
        joined = " ".join(str(row["text"]) for row in rows)
        self.assertIn("Hello class.", joined)
        self.assertIn(long_text[:80], joined.replace("  ", " "))
        for row in rows:
            self.assertEqual(set(row), {"start", "end", "text"})
            self.assertGreaterEqual(float(row["end"]), float(row["start"]))
            self.assertLessEqual(len(str(row["text"])), 400)
        self.assertTrue(model.kwargs.get("vad_filter"))

    def test_model_failure_is_not_swallowed(self) -> None:
        model = _ScriptedModel([], error=RuntimeError("decoder blew up sk-secret"))
        with mock.patch("class_quality.audio.transcribe._model", return_value=model):
            with self.assertRaises(TranscriptionError) as caught:
                transcribe(self.audio)
        self.assertEqual(str(caught.exception), "Local transcription failed")
        self.assertNotIn("sk-secret", str(caught.exception))

    def test_missing_audio_file(self) -> None:
        with self.assertRaises(TranscriptionError) as caught:
            transcribe(str(Path(self.tmp.name) / "missing.wav"))
        self.assertEqual(str(caught.exception), "Cannot read audio")


class _Response:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class WhisperApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.audio = str(Path(self.tmp.name) / "clip.wav")
        with wave.open(self.audio, "w") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(b"\x00\x00" * 16000)
        self.previous = os.environ.get("OPENAI_API_KEY")

    def tearDown(self) -> None:
        if self.previous is None:
            os.environ.pop("OPENAI_API_KEY", None)
        else:
            os.environ["OPENAI_API_KEY"] = self.previous
        self.tmp.cleanup()

    def test_sends_compressed_audio_to_the_whisper_api(self) -> None:
        os.environ["OPENAI_API_KEY"] = "sk-test-secret"
        captured = {}

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["header"] = request.get_header("Authorization")
            captured["body"] = request.data
            return _Response(
                {
                    "text": "Hello class.",
                    "duration": 1.2,
                    "segments": [{"start": 0.1, "end": 1.2, "text": " Hello class. "}],
                }
            )

        with mock.patch("class_quality.audio.transcribe.urlopen", fake_urlopen):
            rows = transcribe(self.audio)
        self.assertEqual(rows, [{"start": 0.1, "end": 1.2, "text": "Hello class."}])
        self.assertEqual(captured["url"], "https://api.openai.com/v1/audio/transcriptions")
        self.assertIn(b"whisper-1", captured["body"])
        self.assertIn(b"verbose_json", captured["body"])
        self.assertIn(b"name=\"file\"", captured["body"])
        self.assertNotIn(b"sk-test-secret", captured["body"])
        self.assertTrue(str(captured["header"]).startswith("Bearer "))

    def test_missing_key_does_not_call_the_api(self) -> None:
        os.environ.pop("OPENAI_API_KEY", None)
        with mock.patch("class_quality.audio.transcribe.urlopen") as urlopen:
            with self.assertRaises(TranscriptionError) as caught:
                transcribe(self.audio)
        urlopen.assert_not_called()
        self.assertEqual(str(caught.exception), "OpenAI API key is not configured")

    def test_rejected_key_is_not_echoed(self) -> None:
        os.environ["OPENAI_API_KEY"] = "sk-test-secret"

        def fake_urlopen(request, timeout=None):
            raise HTTPError(
                request.full_url,
                401,
                "no",
                Message(),
                BytesIO(b"sk-test-secret"),
            )

        with mock.patch("class_quality.audio.transcribe.urlopen", fake_urlopen):
            with self.assertRaises(TranscriptionError) as caught:
                transcribe(self.audio)
        self.assertEqual(str(caught.exception), "OpenAI API key was rejected")
        self.assertNotIn("sk-test-secret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
