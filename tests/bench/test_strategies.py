"""Retraining-strategy replay + confidence-interval helpers behind the published benchmarks."""

import math

import pytest

from bench.strategies import block_bootstrap_ci, mean_ci, replay, synthetic_stream, wilson

pytestmark = pytest.mark.bench
SHORT = (("normal", 4), ("severe", 8))


@pytest.fixture(scope="module")
def stream():
    return synthetic_stream(7, phases=SHORT)


def test_wilson_interval_matches_known_values():
    p, lo, hi = wilson(0, 100)
    assert p == 0 and lo == 0 and hi == pytest.approx(0.037, abs=0.001)
    p, lo, hi = wilson(50, 100)
    assert (lo, hi) == pytest.approx((0.404, 0.596), abs=0.001)


def test_mean_ci_and_block_bootstrap_bracket_the_mean():
    xs = [0.70, 0.72, 0.75, 0.71, 0.74, 0.73, 0.69, 0.76, 0.72, 0.74] * 3
    for m, lo, hi in (mean_ci(xs), block_bootstrap_ci(xs, block=3)):
        assert lo <= m <= hi and math.isfinite(lo) and math.isfinite(hi)


def test_static_never_retrains_and_every_window_always_does(stream):
    assert replay(stream, "static").retrains == 0
    assert replay(stream, "every-window").retrains == len(stream.windows)


def test_driftguard_respects_cooldown_and_gate(stream):
    r = replay(stream, "driftguard", cooldown_windows=1)
    assert 0 < r.retrains <= math.ceil(len(stream.windows) / 2)  # at most every other window
    assert r.promotions <= r.retrains  # the gate can reject challengers


def test_driftguard_recovers_from_concept_drift_like_the_system(stream):
    static, dg = replay(stream, "static"), replay(stream, "driftguard")
    severe = [i for i, m in enumerate(stream.regimes) if m == "severe"]
    late = severe[len(severe) // 2:]  # after the policy had time to react
    acc = lambda r: sum(r.accuracy[i] for i in late) / len(late)  # noqa: E731
    assert acc(dg) > acc(static) + 0.15
