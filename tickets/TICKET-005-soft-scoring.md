# TICKET-005: Soft Signal LLM Scoring

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-002, TICKET-003, scoring_schema.json

## Description
Implement LLM-based scoring for all soft dimensions (structure, individual_interaction, rapport_energy, engagement_breadth, supporting_materials).

## Acceptance Criteria
- [ ] Single local call to Qwen3.6-35B-A3B, Ollama tag `qwen3.6:35b`, at `http://127.0.0.1:11434`. No hosted API. No substitute model.
- [ ] Thinking mode is off.
- [ ] The call receives the full transcript. Do not use the Ollama default context of 2048 tokens. If the packet does not fit, the run fails. Do not truncate.
- [ ] Returns 0–5 scores plus evidence for each soft dimension
- [ ] Prompt uses the `prompt_guidance` from the schema and does not include an expected class or the feedback sheet
- [ ] Temperature = 0, strict JSON output
- [ ] Evidence that is not a quote from the transcript, or a visual fact from the frame step, is rejected
- [ ] Map 0–5 scores to weighted points using `scoring_map` in the schema

## Notes
- Evidence packet = full transcript + visual summary
- The model id is `soft_judge` in `scoring_schema.json`. Do not hardcode a different one.
- Do not tell the model which class you expect
