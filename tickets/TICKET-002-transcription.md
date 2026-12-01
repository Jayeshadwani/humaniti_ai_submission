# TICKET-002: Audio Extraction + Whisper Transcription

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-001

## Description
Extract audio from the uploaded video and produce a timestamped transcript using Whisper (local preferred).

## Acceptance Criteria
- [ ] Function `extract_audio(video_path) -> audio_path`
- [ ] Function `transcribe(audio_path) -> list of {start, end, text}`
- [ ] Transcript is saved or returned with timestamps
- [ ] Handles common video formats (mp4, webm)
- [ ] Graceful failure if no audio track

## Notes
- Use `faster-whisper` or `openai-whisper` (local)
- Keep segments reasonably sized for later LLM use
- Do not send full video to cloud unless necessary
