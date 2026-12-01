# TICKET-008: End-to-End Integration + Hosted Demo

**Priority**: P1  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-007

## Description
Wire the full pipeline into the Gradio app and prepare for hosting.

## Acceptance Criteria
- [ ] Upload video → full pipeline runs → class + evidence displayed
- [ ] Progress indication during processing
- [ ] Error handling for bad files / missing audio
- [ ] README updated with run + deploy instructions
- [ ] App is deployable (Hugging Face Spaces / Streamlit Cloud / similar)
- [ ] No credentials or secrets in repo

## Notes
- Keep privacy in mind (local processing preferred where possible)
- Final output must be clear and useful for the evaluators
