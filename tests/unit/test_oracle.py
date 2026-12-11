"""Synthetic regime-shift generator + ground-truth oracle."""

import numpy as np
import pandas as pd
import pytest

from driftguard import oracle
from driftguard.schemas import CHANNELS, CONTINUOUS_FEATURES, FEATURE_COLUMNS

pytestmark = pytest.mark.unit


def test_columns_and_domains():
    df = oracle.generate(500, seed=1)
    assert list(df.columns) == [*FEATURE_COLUMNS, "label"]
    assert len(df) == 500
    assert set(df["channel"]).issubset(CHANNELS)
    assert df["hour"].between(0, 23).all()
    assert pd.api.types.is_integer_dtype(df["hour"])
    assert set(df["label"].unique()).issubset({0, 1})


def test_same_seed_is_deterministic():
    pd.testing.assert_frame_equal(oracle.generate(300, seed=3), oracle.generate(300, seed=3))
    assert not oracle.generate(300, seed=3).equals(oracle.generate(300, seed=4))


def test_normal_mode_matches_base_parameters():
    df = oracle.generate(20_000, seed=5)
    for f, (mu, sd) in oracle.BASE_PARAMS.items():
        assert abs(df[f].mean() - mu) < 0.05 * sd, f
        assert abs(df[f].std() - sd) / sd < 0.05, f


def test_mean_shift_is_in_units_of_std():
    df = oracle.generate(20_000, mean_shift=1.0, seed=5)
    for f in CONTINUOUS_FEATURES:
        mu, sd = oracle.BASE_PARAMS[f]
        assert abs(df[f].mean() - (mu + sd)) < 0.06 * sd, f


def test_var_scale_multiplies_std():
    df = oracle.generate(20_000, var_scale=2.0, seed=5)
    for f in CONTINUOUS_FEATURES:
        _, sd = oracle.BASE_PARAMS[f]
        assert abs(df[f].std() - 2 * sd) / (2 * sd) < 0.06, f


def test_drift_also_shifts_categorical_mix():
    clean = oracle.generate(10_000, seed=6)
    shifted = oracle.generate(10_000, mean_shift=1.5, seed=6)
    assert (shifted["channel"] == "atm").mean() > (clean["channel"] == "atm").mean() + 0.05


@pytest.mark.parametrize("kw", [{}, {"mean_shift": 1.5, "var_scale": 1.5, "regime": "f2"}])
def test_labels_are_reasonably_balanced(kw):
    rate = oracle.generate(5000, seed=8, **kw)["label"].mean()
    assert 0.2 < rate < 0.8


def test_regimes_have_different_decision_boundaries():
    df = oracle.generate(5000, mean_shift=1.5, seed=9)
    y1 = oracle.label(df, "f1", seed=0)
    y2 = oracle.label(df, "f2", seed=0)
    assert np.mean(y1 != y2) > 0.25


def test_generate_mode_uses_presets():
    pd.testing.assert_frame_equal(
        oracle.generate_mode(400, "severe", seed=2),
        oracle.generate(400, mean_shift=1.5, var_scale=1.5, regime="f2", seed=2),
    )
    pd.testing.assert_frame_equal(
        oracle.generate_mode(400, "normal", seed=2), oracle.generate(400, seed=2)
    )


def test_generate_mode_explicit_params_override_preset():
    pd.testing.assert_frame_equal(
        oracle.generate_mode(400, "moderate", mean_shift=0.0, var_scale=1.0, seed=2),
        oracle.generate(400, mean_shift=0.0, var_scale=1.0, regime="f1", seed=2),
    )


def test_unknown_mode_raises():
    with pytest.raises(ValueError):
        oracle.generate_mode(10, "apocalyptic")


def test_accuracy_drops_under_drift_and_recovers_after_retraining():
    """The core ML claim: v1 collapses on severe drift; a model trained on the
    labelled drifted window recovers."""
    from driftguard.modeling import score_model, train_model

    v1 = train_model(oracle.generate(3000, seed=10))
    assert score_model(v1, oracle.generate(2000, seed=11))["accuracy"] >= 0.88
    severe_test = oracle.generate_mode(2000, "severe", seed=12)
    assert score_model(v1, severe_test)["accuracy"] <= 0.75

    v2 = train_model(oracle.generate_mode(160, "severe", seed=13))
    assert score_model(v2, severe_test)["accuracy"] >= 0.85
