# TICKET-005: Soft Signal LLM Scoring

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-002, TICKET-003, scoring_schema.json

## Description
Implement LLM-based scoring for all soft dimensions (structure, individual_interaction, rapport_energy, engagement_breadth, supporting_materials).

## Acceptance Criteria
- [ ] Single structured LLM call that returns 0–5 scores + short evidence for each soft dimension
- [ ] Prompt uses the `prompt_guidance` from schema for each dimension
- [ ] Temperature = 0, strict JSON output
- [ ] Map 0–5 scores to weighted points using `scoring_map` in schema
- [ ] Include brief evidence quotes/observations

## Notes
- Evidence packet = transcript excerpts + visual summary + basic audio stats
- Instruction: “Do not inflate. Score strictly from evidence.”
- Output must match the structure expected by aggregation ticket
