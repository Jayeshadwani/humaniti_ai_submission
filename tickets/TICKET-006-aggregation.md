# TICKET-006: Score Aggregation + Class Mapping

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-004, TICKET-005, scoring_schema.json

## Description
Combine hard + soft scores, compute total (0–100), and map to class using thresholds in the schema.

## Acceptance Criteria
- [ ] Round the total half-up to two decimals, then apply `class_thresholds`
- [ ] If `face_visible` is below `visual_majority_threshold`, cap Excellent at Good and record that in the evidence
- [ ] The class is this result, not a label from the model
- [ ] Enforce ordinal ranking (Excellent > Good > Average > Poor) when the face ceiling does not apply
- [ ] Return full breakdown: total_score, class, dimension_scores, and whether the ceiling applied

## Notes
- Thresholds, rounding, and the face ceiling are read from the schema
- A total of 80.00 with face majority is Excellent. 79.99 is Good. A total of 90 with face below majority is Good.
