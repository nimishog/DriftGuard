"""Two-sample Kolmogorov-Smirnov drift test for continuous features."""

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.stats import ks_2samp

from driftguard.drift import ks_feature

pytestmark = pytest.mark.unit
rng = np.random.default_rng(1234)
REF = rng.normal(0, 1, 1000)


def test_same_distribution_does_not_alert():
    live = np.random.default_rng(99).normal(0, 1, 200)
    r = ks_feature("x", REF, live)
    assert r.p_value > 0.05
    assert r.breached is False
    assert r.severity == "ok"


def test_one_sigma_shift_with_200_samples_alerts():
    live = np.random.default_rng(7).normal(1.0, 1, 200)
    r = ks_feature("x", REF, live)
    assert r.p_value < 0.05
    assert r.breached is True
    assert r.severity == "alert"


def test_matches_scipy_ks_2samp():
    live = np.random.default_rng(3).normal(0.3, 1.2, 200)
    r = ks_feature("x", REF, live)
    stat, p = ks_2samp(REF, live)
    assert r.statistic == pytest.approx(stat)
    assert r.p_value == pytest.approx(p)


def test_fields():
    r = ks_feature("amount", REF, REF[:200], p_threshold=0.01)
    assert r.feature == "amount"
    assert r.method == "ks"
    assert r.threshold == 0.01
    assert r.psi is None


def test_nans_are_dropped():
    live = np.random.default_rng(4).normal(0, 1, 200)
    with_nan = np.concatenate([live, [np.nan] * 10])
    r = ks_feature("x", REF, with_nan)
    assert r.statistic == pytest.approx(ks_2samp(REF, live).statistic)


def test_empty_input_raises():
    with pytest.raises(ValueError):
        ks_feature("x", REF, np.array([np.nan, np.nan]))


def test_histogram_is_normalised_and_aligned():
    live = np.random.default_rng(5).normal(0.5, 1, 200)
    h = ks_feature("x", REF, live, bins=20).histogram
    assert len(h.bins) == len(h.ref) == len(h.live) == 20
    assert sum(h.ref) == pytest.approx(1.0, abs=1e-6)
    assert sum(h.live) == pytest.approx(1.0, abs=0.02)  # live may fall outside ref range


@settings(max_examples=40, deadline=None)
@given(
    st.lists(st.floats(-1e6, 1e6, allow_nan=False), min_size=2, max_size=60),
    st.lists(st.floats(-1e6, 1e6, allow_nan=False), min_size=2, max_size=60),
)
def test_statistic_and_pvalue_are_bounded(a, b):
    r = ks_feature("x", a, b)
    assert 0.0 <= r.statistic <= 1.0
    assert 0.0 <= r.p_value <= 1.0
