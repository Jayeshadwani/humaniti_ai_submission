# TICKET-007: Evidence Packaging & Final Output

**Priority**: P1  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-006

## Description
Package specific, useful observations tied to evidence (timestamps, quotes, visual facts) for the final user-facing response.

## Acceptance Criteria
- [ ] Output matches `output_schema` in scoring_schema.json
- [ ] At least 4–6 evidence bullets
- [ ] Each bullet references a dimension + concrete evidence
- [ ] Observations are specific (not generic “good interaction”)
- [ ] Class + total_score + dimension breakdown included

## Notes
- This is the highest-weighted evaluation area (usefulness of assessment)
- Pull evidence from both hard rules and LLM soft scores
