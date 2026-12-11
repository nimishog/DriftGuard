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
    if champion_score is None:
        return GateDecision(True, None, challenger_score, margin, "no champion to beat")
    delta = challenger_score - champion_score
    # small epsilon so 0.711 - 0.70 >= 0.01 is not defeated by float rounding
    passed = delta + 1e-9 >= margin and delta > 0
    reason = (
        f"challenger F1 {challenger_score:.3f} beats champion {champion_score:.3f} by {delta:+.3f}"
        if passed
        else f"challenger F1 {challenger_score:.3f} vs champion {champion_score:.3f} "
        f"({delta:+.3f}) is below the required margin {margin:.3f}"
    )
    return GateDecision(passed, champion_score, challenger_score, margin, reason)
