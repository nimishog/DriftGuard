"""Population Stability Index for categorical / binned features."""

import math

import numpy as np
import pytest

from driftguard.drift import psi, psi_feature

pytestmark = pytest.mark.unit


def test_identical_distributions_have_zero_psi():
    assert psi([0.25] * 4, [0.25] * 4) == pytest.approx(0.0, abs=1e-12)


def test_hand_computed_value():
    # (0.25-0.5)ln(0.25/0.5) + (0.75-0.5)ln(0.75/0.5) = 0.27465
    assert psi([0.5, 0.5], [0.25, 0.75]) == pytest.approx(0.27465, abs=1e-4)


def test_empty_bins_are_smoothed_not_infinite():
    v = psi([0.5, 0.5, 0.0], [0.4, 0.4, 0.2])
    assert math.isfinite(v) and v > 0


def test_length_mismatch_raises():
    with pytest.raises(ValueError):
        psi([0.5, 0.5], [1.0])


def test_categorical_no_drift_is_ok():
    rng = np.random.default_rng(0)
    cats, p = ["web", "mobile", "pos", "atm"], [0.4, 0.35, 0.2, 0.05]
    r = psi_feature("channel", rng.choice(cats, 2000, p=p), rng.choice(cats, 2000, p=p), categorical=True)
    assert r.psi < 0.10
    assert r.severity == "ok" and r.breached is False


def test_categorical_large_shift_alerts():
    rng = np.random.default_rng(0)
    cats = ["web", "mobile", "pos", "atm"]
    ref = rng.choice(cats, 2000, p=[0.4, 0.35, 0.2, 0.05])
    live = rng.choice(cats, 200, p=[0.15, 0.15, 0.2, 0.5])
    r = psi_feature("channel", ref, live, categorical=True)
    assert r.psi >= 0.25
    assert r.severity == "alert" and r.breached is True
    assert r.method == "psi" and r.p_value is None
    assert r.statistic == pytest.approx(r.psi)
    assert r.threshold == 0.25


def test_warning_band_between_010_and_025():
    ref = ["a"] * 500 + ["b"] * 500
    live = ["a"] * 300 + ["b"] * 700  # PSI ~= 0.169
    r = psi_feature("c", ref, live, categorical=True)
    assert 0.10 <= r.psi < 0.25
    assert r.severity == "warning"
    assert r.breached is False


def test_unseen_live_category_is_its_own_bin():
    ref = ["web"] * 100 + ["pos"] * 100
    live = ["web"] * 100 + ["crypto"] * 100
    r = psi_feature("channel", ref, live, categorical=True)
    assert "crypto" in r.histogram.bins
    assert math.isfinite(r.psi) and r.breached


def test_numeric_binned_feature_shift_alerts():
    rng = np.random.default_rng(1)
    ref = rng.integers(0, 24, 2000)
    live = (rng.integers(0, 24, 200) % 6) + 18  # concentrated late-night traffic
    r = psi_feature("hour", ref, live, categorical=False, bins=6)
    assert r.breached
    assert len(r.histogram.bins) <= 6
    assert sum(r.histogram.ref) == pytest.approx(1.0, abs=1e-6)
