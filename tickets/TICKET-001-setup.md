# TICKET-001: Project Setup & Gradio Skeleton

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: None

## Description
Create the basic project structure and a working Gradio app skeleton that accepts a video file (or URL) and returns a placeholder assessment.

## Acceptance Criteria
- [ ] `app.py` with Gradio interface
- [ ] Video upload (and optional URL input)
- [ ] Placeholder output showing “Assessment will appear here”
- [ ] `requirements.txt` with core deps (gradio, openai-whisper or faster-whisper, opencv-python, etc.)
- [ ] Basic README with run instructions
- [ ] Project can be launched locally with `python app.py`

## Notes
- Keep UI simple: upload → process → show class + evidence
- Do not implement scoring yet
- Structure folders: `src/`, `tickets/`, `scoring_schema.json` already exists
