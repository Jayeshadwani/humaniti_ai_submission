# TICKET-009: Labelled-set ranking gate

**Priority**: P0 for submission  
**Status**: Blocked until the sample recordings and their labels are available  
**Assignee**: Developer proposes, PM decides, Tester confirms  
**Depends on**: TICKET-008

## Description
Run the pipeline on the labelled sample recordings. Submission is blocked unless Excellent ranks strictly above Good, Good above Average, and Average above Poor.

Do not use the written feedback sheet as labels, and do not tune weights from it.

## Acceptance Criteria
- [ ] Every labelled sample recording has been scored
- [ ] The order Excellent > Good > Average > Poor holds, or submission stays blocked
- [ ] Any proposed weight or cutoff change is written up and not applied until the PM edits `scoring_schema.json`
- [ ] The feedback sheet was not used as ground truth

## Notes
- Do not overfit and do not special-case a teacher name
- Prefer a small threshold proposal over a new dimension
- The tester confirms the order. The developer does not close this ticket.
