"""Champion-Challenger validation gate."""

import pytest

from services.trainer.gate import evaluate_gate

pytestmark = pytest.mark.unit


def test_no_champion_passes():
    assert evaluate_gate(None, 0.8, 0.01).passed


def test_clearly_better_challenger_passes():
    d = evaluate_gate(0.70, 0.90, 0.01)
    assert d.passed and d.champion_score == 0.70 and d.challenger_score == 0.90


@pytest.mark.parametrize("champion,challenger", [(0.80, 0.80), (0.80, 0.805), (0.90, 0.70)])
def test_ties_marginal_and_worse_are_rejected(champion, challenger):
    d = evaluate_gate(champion, challenger, 0.01)
    assert not d.passed
    assert d.reason


def test_margin_boundary():
    assert evaluate_gate(0.70, 0.711, 0.01).passed
