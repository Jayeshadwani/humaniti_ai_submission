"""Scoring. Hard rules and the local soft judge."""

from class_quality.scoring.hard import hard_evidence, score_hard
from class_quality.scoring.soft import score_soft

__all__ = ["hard_evidence", "score_hard", "score_soft"]
