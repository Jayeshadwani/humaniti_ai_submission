"""Gradio app. Upload a recording, run the local pipeline, show the class."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))


def _load_local_env(path: Path) -> None:
    """Load a gitignored .env. Do not override a variable already set, and do not log values."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :].strip()
        name, value = stripped.split("=", 1)
        name = name.strip()
        if not name or name in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ[name] = value


_load_local_env(ROOT / ".env")

import gradio as gr

from class_quality.audio.transcribe import TranscriptionError
from class_quality.output import OutputError
from class_quality.pipeline import PipelineError, render_assessment, run
from class_quality.schema import SchemaError
from class_quality.scoring.aggregate import AggregateError
from class_quality.scoring.hard import HardScoreError
from class_quality.scoring.soft import SoftScoreError
from class_quality.visual.frames import VisualSignalError

_PIPELINE_ERRORS = (
    PipelineError,
    TranscriptionError,
    VisualSignalError,
    SoftScoreError,
    HardScoreError,
    AggregateError,
    OutputError,
    SchemaError,
)


def assess(video_file, video_url: str | None, progress=gr.Progress()):
    path = _video_path(video_file)
    if not path:
        if video_url and str(video_url).strip():
            raise gr.Error("Upload the recording. A remote URL is not downloaded.")
        raise gr.Error("Upload a video file.")
    try:
        payload = run(path, progress=progress)
    except _PIPELINE_ERRORS as exc:
        raise gr.Error(str(exc)) from exc
    return render_assessment(payload)


def build_demo() -> gr.Blocks:
    with gr.Blocks(title="Class quality assessor") as demo:
        gr.Markdown(
            "# Class quality assessor\n\n"
            "Upload a class recording, then press Process. "
            "Transcription uses the OpenAI Whisper API. Frame labels stay on this machine. "
            "A remote URL is not downloaded."
        )
        video = gr.Video(label="Video file", sources=["upload"])
        video_url = gr.Textbox(
            label="Video URL (optional, not fetched)",
            placeholder="Upload the file instead of pasting a URL",
        )
        process = gr.Button("Process")
        assessment = gr.Markdown("Assessment will appear here")
        process.click(fn=assess, inputs=[video, video_url], outputs=assessment)
    return demo


def main() -> None:
    raw_port = os.environ.get("PORT", "").strip()
    port = int(raw_port) if raw_port else 7860
    host = os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1")
    build_demo().launch(share=False, server_name=host, server_port=port)


def _video_path(value) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    if isinstance(value, dict):
        for key in ("path", "name", "video"):
            found = value.get(key)
            if isinstance(found, str) and found.strip():
                return found
    path = getattr(value, "path", None)
    if isinstance(path, str) and path.strip():
        return path
    return None


if __name__ == "__main__":
    main()
