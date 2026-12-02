"""Extract audio locally and transcribe it with the OpenAI Whisper API.

Frame labels stay on this machine. The video file is not sent. A compressed
audio file is sent to ``https://api.openai.com/v1/audio/transcriptions``.
This module does not score and does not label frames.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

_MAX_SEGMENT_CHARS = 400
_WHISPER_URL = "https://api.openai.com/v1/audio/transcriptions"
_WHISPER_MODEL = "whisper-1"
_MAX_AUDIO_BYTES = 25 * 1024 * 1024


class TranscriptionError(Exception):
    """The recording could not be extracted or transcribed."""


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


class _ApiSegment:
    def __init__(self, start: float, end: float, text: str) -> None:
        self.start = float(start)
        self.end = float(end)
        self.text = text


class _OpenAIWhisper:
    """Hosted Whisper. The acceptance tests replace ``_model`` and never call this."""

    def transcribe(self, path: str, **kwargs):
        prepared = _speech_file(Path(path))
        try:
            payload = _request_transcript(prepared)
        finally:
            prepared.unlink(missing_ok=True)
        return iter(_api_segments(payload)), None


def _model():
    return _OpenAIWhisper()


def _speech_file(audio_path: Path) -> Path:
    """32 kbps mono mp3, small enough for the 512 MB host and the 25 MB API limit."""
    fd, raw_path = tempfile.mkstemp(prefix="class-speech-", suffix=".mp3")
    os.close(fd)
    dest = Path(raw_path)
    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-y",
        "-i",
        str(audio_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "32k",
        str(dest),
    ]
    try:
        result = _run(command)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    if result.returncode != 0 or not dest.is_file() or dest.stat().st_size <= 0:
        dest.unlink(missing_ok=True)
        raise TranscriptionError("Could not prepare audio for transcription")
    if dest.stat().st_size > _MAX_AUDIO_BYTES:
        dest.unlink(missing_ok=True)
        raise TranscriptionError("Audio is too long for the transcription API")
    return dest


def _request_transcript(audio_path: Path) -> dict:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise TranscriptionError("OpenAI API key is not configured")
    body, boundary = _multipart(audio_path)
    request = Request(
        _WHISPER_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=600) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        exc.read()
        if exc.code in {401, 403}:
            raise TranscriptionError("OpenAI API key was rejected") from None
        raise TranscriptionError("Transcription request failed") from None
    except URLError as exc:
        raise TranscriptionError("Transcription request failed") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TranscriptionError("Transcription returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise TranscriptionError("Transcription returned invalid JSON")
    return payload


def _multipart(audio_path: Path) -> tuple[bytes, str]:
    boundary = "----classqualitywhisper"
    data = audio_path.read_bytes()
    fields = [
        ("model", _WHISPER_MODEL),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "segment"),
    ]
    chunks: list[bytes] = []
    for name, value in fields:
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
        )
    filename = audio_path.name.replace('"', "")
    chunks.append(
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            "Content-Type: audio/mpeg\r\n\r\n"
        ).encode()
    )
    chunks.append(data)
    chunks.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(chunks), boundary


def _api_segments(payload: dict) -> list[_ApiSegment]:
    rows = []
    for item in payload.get("segments") or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "")
        if not text.strip():
            continue
        rows.append(_ApiSegment(float(item.get("start") or 0), float(item.get("end") or 0), text))
    if rows:
        return rows
    text = str(payload.get("text") or "").strip()
    if not text:
        return []
    return [_ApiSegment(0.0, float(payload.get("duration") or 0), text)]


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
