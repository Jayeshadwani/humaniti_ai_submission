# TICKET-009: Calibration on Sample Recordings

**Priority**: P2  
**Status**: Blocked (needs sample data + working pipeline)  
**Assignee**: Developer + PM review  
**Depends on**: TICKET-008

## Description
Run the pipeline on the provided sample recordings and adjust thresholds/weights (if needed) so known Excellent > Good > Average > Poor order is preserved with margin.

## Acceptance Criteria
- [ ] All sample videos processed
- [ ] Ranking matches known labels (or documented exceptions)
- [ ] Any weight/threshold changes updated in `scoring_schema.json`
- [ ] Short calibration notes added to README

## Notes
- Do not overfit
- Prefer small threshold tweaks over large weight changes
- Document final rubric for the 300-word submission note
