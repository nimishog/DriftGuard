"""Prometheus metrics contract."""

import pytest
from prometheus_client import generate_latest

from driftguard import oracle
from driftguard.drift import evaluate_window
from driftguard.metrics import FEATURE_DRIFT_PSI, FEATURE_DRIFT_PVALUE, REGISTRY, record_drift
from driftguard.schemas import FEATURE_COLUMNS

pytestmark = pytest.mark.unit


def families():
    return {m.name: m for m in REGISTRY.collect()}


def test_required_metrics_are_registered_with_types():
    f = families()
    assert f["prediction_latency_seconds"].type == "histogram"
    assert f["model_swap_duration_seconds"].type == "gauge"
    assert f["active_model_version"].type == "gauge"
    assert f["feature_drift_pvalue"].type == "gauge"


def test_record_drift_sets_per_feature_gauges():
    ref = oracle.generate(1000, seed=1)[list(FEATURE_COLUMNS)]
    report = evaluate_window(ref, oracle.generate_mode(200, "severe", seed=2))
    record_drift(report)
    assert FEATURE_DRIFT_PVALUE.labels(feature="amount")._value.get() == pytest.approx(
        report.features["amount"].p_value
    )
    assert FEATURE_DRIFT_PSI.labels(feature="channel")._value.get() == pytest.approx(
        report.features["channel"].psi
    )
    text = generate_latest(REGISTRY).decode()
    assert 'feature_drift_pvalue{feature="amount"}' in text
