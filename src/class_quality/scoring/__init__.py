"""Scoring. Hard rules, the local soft judge, and the class cutoff."""

from class_quality.scoring.aggregate import aggregate
from class_quality.scoring.hard import hard_evidence, score_hard
from class_quality.scoring.soft import score_soft

__all__ = ["aggregate", "hard_evidence", "score_hard", "score_soft"]
