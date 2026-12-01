"""Acceptance tests for TICKET-008: End-to-End Integration + Hosted Demo.

Encodes the ticket acceptance criteria. Uses stand-ins so no model is downloaded.
Does not edit implementation or developer tests.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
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


class Ticket008AcceptanceTest(unittest.TestCase):
    """Maps directly to TICKET-008 acceptance criteria."""

    def test_upload_runs_full_pipeline_and_displays_class_plus_evidence(self) -> None:
        """Upload video → full pipeline runs → class + evidence displayed."""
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

        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            audio = Path(handle.name + ".wav")
            audio.write_bytes(b"RIFF")
            with (
                patch("class_quality.pipeline.extract_audio", return_value=str(audio)),
                patch("class_quality.pipeline.transcribe", return_value=segments),
                patch("class_quality.pipeline.sample_frames", return_value=visual),
                patch("class_quality.pipeline.score_hard", return_value=hard_scores),
                patch("class_quality.pipeline.hard_evidence", return_value=notes),
                patch("class_quality.pipeline.score_soft", return_value=soft) as soft_score,
                patch("class_quality.pipeline.aggregate", return_value={"class": "good"}),
                patch("class_quality.pipeline.package_output", return_value=packaged),
            ):
                result = run(handle.name)

        self.assertEqual(result["class"], "good")
        self.assertIn("evidence", result)
        # Ending is preserved for the soft judge
        self.assertEqual(soft_score.call_args.args[0][-1]["text"], "That is the ending.")
        markdown = render_assessment(result)
        self.assertIn("Good", markdown)
        self.assertIn("practice at home", markdown)
        self.assertIn("That is the ending.", markdown)

    def test_progress_indication_during_processing(self) -> None:
        """Progress indication during processing."""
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

        messages = [item[1] for item in steps]
        self.assertIn("Transcribing the full recording", messages)
        self.assertIn("Assessment ready", messages)

    def test_error_handling_for_bad_files_and_missing_audio(self) -> None:
        """Error handling for bad files / missing audio. Does not invent a class."""
        with self.assertRaises(PipelineError):
            run("/tmp/does-not-exist-class.mp4")

        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            with patch("class_quality.pipeline.extract_audio", side_effect=TranscriptionError("No audio track")):
                with self.assertRaises(TranscriptionError):
                    run(handle.name)

    def test_url_is_not_downloaded(self) -> None:
        """A pasted URL is rejected; the recording must be uploaded."""
        with self.assertRaises(gr.Error) as ctx:
            app.assess(None, "https://example.com/class.mp4")
        self.assertIn("not downloaded", str(ctx.exception).lower())

    def test_no_secrets_and_local_only(self) -> None:
        """No credentials or secrets; soft judge stays local."""
        # Launch defaults to local bind and share=False
        source = Path(app.__file__).read_text(encoding="utf-8")
        self.assertIn("share=False", source)
        self.assertIn("127.0.0.1", source)
        # README mentions no API keys and local Ollama
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Do not put API keys", readme)
        self.assertIn("127.0.0.1:11434", readme)


if __name__ == "__main__":
    unittest.main()
