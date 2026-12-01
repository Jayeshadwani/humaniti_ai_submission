# TICKET-006: Score Aggregation + Class Mapping

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-004, TICKET-005, scoring_schema.json

## Description
Combine hard + soft scores, compute total (0–100), and map to class using thresholds in the schema.

## Acceptance Criteria
- [ ] Sum all dimension scores
- [ ] Apply `class_thresholds` from schema (Excellent ≥80, Good ≥65, etc.)
- [ ] Enforce ordinal ranking (Excellent > Good > Average > Poor)
- [ ] Return full breakdown: total_score, class, dimension_scores
- [ ] Pure function, easy to unit test

## Notes
- Thresholds must be read from schema — no hardcoding
- If total falls on boundary, follow the min values defined
