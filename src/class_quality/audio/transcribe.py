"""Extract audio and transcribe it on this machine.

Does not score, does not label frames, and does not send media to a hosted API.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

_MAX_SEGMENT_CHARS = 400
_DEFAULT_MODEL = "base"
_MODELS: dict[str, object] = {}


class TranscriptionError(Exception):
    """The recording could not be extracted or transcribed locally."""


def extract_audio(video_path: str) -> str:
    """Write a 16 kHz mono wav and return its path. Raises if there is no audio."""
    source = Path(video_path)
    if not source.is_file():
        raise TranscriptionError("Cannot read video")

    fd, raw_path = tempfile.mkstemp(prefix="class-audio-", suffix=".wav")
    os.close(fd)
    audio_path = Path(raw_path)
    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:a:0",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(audio_path),
    ]
    try:
        result = _run(command)
    except Exception:
        audio_path.unlink(missing_ok=True)
        raise
    if result.returncode != 0 or audio_path.stat().st_size <= 44:
        audio_path.unlink(missing_ok=True)
        raise TranscriptionError(_extraction_message(result.stderr))
    return str(audio_path)


def transcribe(audio_path: str) -> list[dict[str, float | str]]:
    """Return timestamped segments for the whole audio file.

    Each item is ``{"start": seconds, "end": seconds, "text": str}``.
    A file with no speech returns an empty list. Model failures raise.
    """
    source = Path(audio_path)
    if not source.is_file():
        raise TranscriptionError("Cannot read audio")
    try:
        model = _model()
        segments, _info = model.transcribe(
            str(source),
            vad_filter=True,
            beam_size=5,
        )
        rows: list[dict[str, float | str]] = []
        for segment in segments:
            rows.extend(_pack_segment(segment.start, segment.end, segment.text))
        return rows
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError("Local transcription failed") from exc


def _model():
    size = os.environ.get("WHISPER_MODEL", "").strip() or _DEFAULT_MODEL
    cached = _MODELS.get(size)
    if cached is not None:
        return cached
    from faster_whisper import WhisperModel

    model = WhisperModel(size, device="cpu", compute_type="int8")
    _MODELS[size] = model
    return model


def _pack_segment(start: float, end: float, text: str) -> list[dict[str, float | str]]:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    start_s = float(start)
    end_s = float(end)
    if end_s < start_s:
        end_s = start_s
    parts = _split_text(cleaned, _MAX_SEGMENT_CHARS)
    if len(parts) == 1:
        return [{"start": start_s, "end": end_s, "text": parts[0]}]

    total = sum(len(part) for part in parts) or 1
    span = end_s - start_s
    cursor = start_s
    rows: list[dict[str, float | str]] = []
    consumed = 0
    for index, part in enumerate(parts):
        consumed += len(part)
        part_end = end_s if index == len(parts) - 1 else start_s + span * (consumed / total)
        rows.append({"start": cursor, "end": part_end, "text": part})
        cursor = part_end
    return rows


def _split_text(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        pieces = [sentence] if len(sentence) <= limit else _split_words(sentence, limit)
        for piece in pieces:
            if not current:
                current = piece
            elif len(current) + 1 + len(piece) <= limit:
                current = f"{current} {piece}"
            else:
                chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    return chunks


def _split_words(text: str, limit: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for word in text.split():
        if len(word) > limit:
            if current:
                chunks.append(current)
                current = ""
            for offset in range(0, len(word), limit):
                chunks.append(word[offset : offset + limit])
            continue
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= limit:
            current = f"{current} {word}"
        else:
            chunks.append(current)
            current = word
    if current:
        chunks.append(current)
    return chunks


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise TranscriptionError(
            f"{command[0]} is required for local transcription and was not found"
        ) from exc


def _extraction_message(stderr: str) -> str:
    text = (stderr or "").lower()
    if "matches no streams" in text or "does not contain any stream" in text:
        return "No audio track"
    if (
        "invalid data found when processing input" in text
        or "moov atom not found" in text
        or "error opening input" in text
    ):
        return "Cannot read video"
    snippet = " ".join((stderr or "").split())
    if len(snippet) > 240:
        snippet = snippet[:240]
    if snippet:
        return f"Could not extract audio: {snippet}"
    return "Could not extract audio"
