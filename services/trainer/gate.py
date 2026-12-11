"""Champion-Challenger validation gate."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GateDecision:
    passed: bool
    champion_score: float | None
    challenger_score: float
    margin: float
    reason: str


def evaluate_gate(champion_score: float | None, challenger_score: float, margin: float) -> GateDecision:
    """Promote iff there is no champion or ``challenger - champion >= margin`` (margin > 0)."""
    raise NotImplementedError
