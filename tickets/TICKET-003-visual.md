# TICKET-003: Frame Sampling + Visual Hard Signals

**Priority**: P0  
**Status**: Ready  
**Assignee**: Developer  
**Depends on**: TICKET-001

## Description
Sample frames at fixed intervals and compute visual hard signals (background, face visible, lighting) according to `scoring_schema.json`.

## Acceptance Criteria
- [ ] Sample frames every ~30 seconds (configurable from schema)
- [ ] For each frame, determine:
  - background_clean (yes/no)
  - face_visible (yes/no)
  - lighting_adequate (yes/no)
- [ ] Compute majority percentages (>= 60% threshold from schema)
- [ ] Return structured result usable by hard scoring
- [ ] Vision analysis can be local or via permitted multimodal model

## Notes
- Majority rule is defined in schema (`visual_majority_threshold`)
- Output should be deterministic for the same frames
- Document which vision model/API is used
