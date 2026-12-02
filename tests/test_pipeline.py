"""TICKET-008 developer tests. The stages are stand-ins. No model is downloaded."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import app  # noqa: E402
import gradio as gr  # noqa: E402
from class_quality.audio.transcribe import TranscriptionError  # noqa: E402
from class_quality.pipeline import PipelineError, render_assessment, run  # noqa: E402


def _payload() -> dict:
    return {
        "class": "good",
        "total_score": 72,
        "ceiling_applied": False,
        "dimension_scores": {"homework": 12, "visual_production": 10, "structure": 9},
        "evidence": [
            {
                "dimension": "homework",
                "observation": 'The teacher said "Please practice at home tonight".',
                "evidence": '"Please practice at home tonight" at 12s includes "practice at home".',
            },
            {
                "dimension": "structure",
                "observation": "The close summarised the work.",
                "evidence": "That is the ending.",
            },
        ],
    }


class PipelineTest(unittest.TestCase):
    def test_upload_runs_every_stage_and_keeps_the_ending(self) -> None:
        segments = [
            {"start": 0, "end": 2, "text": "Hello class."},
            {"start": 90, "end": 95, "text": "That is the ending."},
        ]
        visual = {
            "duration_seconds": 100,
            "frames": [{"timestamp": 0, "background_clean": True, "face_visible": True, "lighting_adequate": True}],
        }
        hard_scores = {"homework": 12, "visual_production": 10}
        notes = {"homework": "quoted", "visual_production": "frames"}
        soft = [{"dimension": "structure", "points": 9, "observation": "x", "evidence": "That is the ending."}]
        packaged = _payload()
        steps = []

        def progress(fraction, desc=None, message=None):
            steps.append((fraction, desc or message))

        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            audio = Path(handle.name + ".wav")
            audio.write_bytes(b"RIFF")
            with (
                patch("class_quality.pipeline.extract_audio", return_value=str(audio)) as extract,
                patch("class_quality.pipeline.transcribe", return_value=segments) as transcribe,
                patch("class_quality.pipeline.sample_frames", return_value=visual) as frames,
                patch("class_quality.pipeline.score_hard", return_value=hard_scores) as hard,
                patch("class_quality.pipeline.hard_evidence", return_value=notes),
                patch("class_quality.pipeline.score_soft", return_value=soft) as soft_score,
                patch("class_quality.pipeline.aggregate", return_value={"class": "good"}) as total,
                patch("class_quality.pipeline.package_output", return_value=packaged) as package,
            ):
                result = run(handle.name, progress=progress)
        self.assertFalse(audio.exists())
        self.assertEqual(result["class"], "good")
        extract.assert_called_once()
        transcribe.assert_called_once()
        frames.assert_called_once()
        self.assertEqual(hard.call_args.args[0][-1]["text"], "That is the ending.")
        self.assertEqual(soft_score.call_args.args[0][-1]["text"], "That is the ending.")
        self.assertEqual(soft_score.call_count, 1)
        self.assertEqual(total.call_args.args[0]["structure"], 9)
        package.assert_called_once()
        self.assertIn("Transcribing the full recording", [item[1] for item in steps])
        self.assertIn("Assessment ready", [item[1] for item in steps])

    def test_progress_does_not_delete_the_upload(self) -> None:
        steps = []

        def progress(fraction, desc=None, message=None):
            steps.append((fraction, desc or message))

        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            with (
                patch("class_quality.pipeline.extract_audio", return_value=handle.name),
                patch("class_quality.pipeline.transcribe", return_value=[]),
                patch("class_quality.pipeline.sample_frames", return_value={"duration_seconds": 1, "frames": []}),
                patch("class_quality.pipeline.score_hard", return_value={}),
                patch("class_quality.pipeline.hard_evidence", return_value={}),
                patch("class_quality.pipeline.score_soft", return_value=[]),
                patch("class_quality.pipeline.aggregate", return_value={"class": "poor"}),
                patch("class_quality.pipeline.package_output", return_value=_payload()),
            ):
                run(handle.name, progress=progress)
            self.assertTrue(Path(handle.name).exists())
        self.assertIn("Transcribing the full recording", [item[1] for item in steps])
        self.assertIn("Assessment ready", [item[1] for item in steps])

    def test_missing_file_and_missing_audio_do_not_invent_a_class(self) -> None:
        with self.assertRaises(PipelineError):
            run("/tmp/does-not-exist-class-recording.mp4")
        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            with patch(
                "class_quality.pipeline.extract_audio",
                side_effect=TranscriptionError("No audio track"),
            ):
                with self.assertRaises(TranscriptionError) as caught:
                    run(handle.name)
        self.assertIn("No audio track", str(caught.exception))


class AppTest(unittest.TestCase):
    def test_upload_is_rendered_and_errors_stay_errors(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            with patch("app.run", return_value=_payload()):
                text = app.assess(handle.name, "", progress=lambda *_a, **_k: None)
        self.assertIn("# Good", text)
        self.assertIn("practice at home", text)
        self.assertIn("That is the ending.", text)
        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            with patch("app.run", side_effect=TranscriptionError("No audio track")):
                with self.assertRaises(gr.Error) as caught:
                    app.assess(handle.name, "", progress=lambda *_a, **_k: None)
        self.assertIn("No audio track", str(caught.exception))
        self.assertNotIn("Average", str(caught.exception))
        with self.assertRaises(gr.Error):
            app.assess(None, "https://example.com/class.mp4", progress=lambda *_a, **_k: None)

    def test_env_file_does_not_override_or_echo_the_key(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("OPENAI_API_KEY=sk-from-file\n# comment\nexport OTHER=1\n", encoding="utf-8")
            previous = os.environ.get("OPENAI_API_KEY")
            os.environ["OPENAI_API_KEY"] = "sk-already-set"
            try:
                app._load_local_env(path)
                self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-already-set")
                del os.environ["OPENAI_API_KEY"]
                app._load_local_env(path)
                self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-from-file")
                self.assertEqual(os.environ["OTHER"], "1")
            finally:
                os.environ.pop("OTHER", None)
                if previous is None:
                    os.environ.pop("OPENAI_API_KEY", None)
                else:
                    os.environ["OPENAI_API_KEY"] = previous
        text = render_assessment(_payload())
        self.assertIn("Good", text)
        self.assertIn("72", text)
        self.assertIn("practice at home", text)


if __name__ == "__main__":
    unittest.main()
