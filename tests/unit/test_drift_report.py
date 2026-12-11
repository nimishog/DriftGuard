"""Window-level drift evaluation across all monitored features."""

import pytest

from driftguard import oracle
from driftguard.drift import DriftConfig, evaluate_window
from driftguard.schemas import CONTINUOUS_FEATURES, DRIFT_METHODS, FEATURE_COLUMNS

pytestmark = pytest.mark.unit

@pytest.fixture(scope="module")
def REF():
    return oracle.generate(1000, seed=1)[list(FEATURE_COLUMNS)]


def test_clean_window_has_no_breach(REF):
    # family-wise FPR is ~5-7% per window (measured in bench/eval_pipeline.py); seed 3 is a typical draw
    report = evaluate_window(REF, oracle.generate(200, seed=3))
    assert report.any_breach is False
    assert report.breached_features == []


def test_severe_window_breaches_all_continuous_features(REF):
    report = evaluate_window(REF, oracle.generate_mode(200, "severe", seed=3))
    assert report.any_breach is True
    assert set(CONTINUOUS_FEATURES).issubset(report.breached_features)


def test_report_structure(REF):
    report = evaluate_window(REF, oracle.generate(200, seed=4), window_id="w-42")
    assert report.window_id == "w-42"
    assert report.n == 200
    assert set(report.features) == set(FEATURE_COLUMNS)
    for name, fd in report.features.items():
        assert fd.method == DRIFT_METHODS[name]
        assert fd.feature == name
    assert report.compute_ms >= 0


def test_generated_window_id_when_absent(REF):
    assert evaluate_window(REF, oracle.generate(200, seed=4)).window_id


def test_thresholds_come_from_config(REF):
    severe = oracle.generate_mode(200, "severe", seed=3)
    report = evaluate_window(REF, severe, DriftConfig(psi_threshold=1e9, psi_warning=1e9))
    assert report.features["channel"].breached is False
    assert report.features["amount"].breached is True


def test_extra_columns_are_ignored(REF):
    window = oracle.generate(200, seed=5)
    window["request_id"] = "x"
    assert evaluate_window(REF, window).n == 200


def test_missing_feature_raises(REF):
    with pytest.raises((KeyError, ValueError)):
        evaluate_window(REF, oracle.generate(200, seed=5).drop(columns=["amount"]))
