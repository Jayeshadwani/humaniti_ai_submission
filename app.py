"""Gradio skeleton. Accepts a recording and shows a placeholder. Does not score."""

from __future__ import annotations

import os

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

PLACEHOLDER = "Assessment will appear here"


def assess(video_file: str | None, video_url: str | None) -> str:
    has_file = bool(video_file)
    has_url = bool(video_url and video_url.strip())
    if not has_file and not has_url:
        raise gr.Error("Upload a video file or paste a URL.")
    return PLACEHOLDER


def build_demo() -> gr.Blocks:
    with gr.Blocks() as demo:
        gr.Markdown(
            "# Class quality assessor\n\n"
            "Upload a class recording or paste a URL, then process. "
            "Class and evidence are not scored in this build."
        )
        video = gr.Video(label="Video file", sources=["upload"])
        video_url = gr.Textbox(
            label="Video URL (optional)",
            placeholder="https://example.com/class.mp4",
        )
        process = gr.Button("Process")
        assessment = gr.Textbox(label="Class and evidence", lines=6)
        process.click(fn=assess, inputs=[video, video_url], outputs=assessment)
    return demo


def main() -> None:
    build_demo().launch(share=False, server_name="127.0.0.1")


if __name__ == "__main__":
    main()
