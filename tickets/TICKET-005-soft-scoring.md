# TICKET-005: Soft Signal LLM Scoring

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-002, TICKET-003, scoring_schema.json

## Description
Implement LLM-based scoring for all soft dimensions (structure, individual_interaction, rapport_energy, engagement_breadth, supporting_materials).

## Acceptance Criteria
- [ ] Single local model call. No hosted API.
- [ ] The call receives the full transcript. If it does not fit, the run fails. Do not truncate.
- [ ] Returns 0–5 scores plus evidence for each soft dimension
- [ ] Prompt uses the `prompt_guidance` from the schema and does not include an expected class or the feedback sheet
- [ ] Temperature = 0, strict JSON output
- [ ] Evidence that is not a quote from the transcript, or a visual fact from the frame step, is rejected
- [ ] Map 0–5 scores to weighted points using `scoring_map` in the schema

## Notes
- Evidence packet = full transcript + visual summary
- Do not tell the model which class you expect
