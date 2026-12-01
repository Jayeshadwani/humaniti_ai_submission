# TICKET-004: Hard Signal Scoring Engine

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-002, TICKET-003, scoring_schema.json

## Description
Implement deterministic scoring for hard dimensions (homework + visual_production) exactly as defined in the schema.

## Acceptance Criteria
- [ ] Load weights, rules, and thresholds from `scoring_schema.json`
- [ ] Homework: a phrase in `homework_phrases_anywhere` counts anywhere; a word in `homework_single_words_in_close_only` counts only in the close (the longer of the final 20% and the final 3 minutes)
- [ ] "show" does not count as "hw"
- [ ] Visual production: map majority counts to points (15/10/5/0), using frames sampled across the whole class
- [ ] Return `{dimension_id: score}` for hard dimensions only
- [ ] Unit-testable pure functions (no side effects)

## Notes
- Do not hardcode any numbers — read from schema
- Homework phrases and single words are listed separately in the schema. Do not merge them back into one keyword list.
