# TICKET-004: Hard Signal Scoring Engine

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-002, TICKET-003, scoring_schema.json

## Description
Implement deterministic scoring for hard dimensions (homework + visual_production) exactly as defined in the schema.

## Acceptance Criteria
- [ ] Load weights, rules, and thresholds from `scoring_schema.json`
- [ ] Homework: binary detection using keywords + context (near end preferred)
- [ ] Visual production: map majority counts to points (15/10/5/0)
- [ ] Return `{dimension_id: score}` for hard dimensions only
- [ ] Unit-testable pure functions (no side effects)

## Notes
- Do not hardcode any numbers — read from schema
- Homework detection should be conservative (clear assignment only)
