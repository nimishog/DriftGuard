"""Serving-path telemetry helpers."""

import pytest

from services.serving_api.app.telemetry import LatencyTracker, rolling_metrics

pytestmark = pytest.mark.unit


def test_latency_percentiles():
    t = LatencyTracker(maxlen=1000)
    assert t.percentiles() == {"p50": 0.0, "p95": 0.0, "p99": 0.0, "count": 0}
    for ms in range(1, 101):
        t.record(float(ms))
    p = t.percentiles()
    assert p["count"] == 100
    assert p["p50"] == pytest.approx(50.5, abs=1)
    assert p["p95"] == pytest.approx(95, abs=1.5)


def test_latency_ring_buffer():
    t = LatencyTracker(maxlen=10)
    for ms in range(100):
        t.record(float(ms))
    assert t.percentiles()["count"] == 10


def test_rolling_metrics():
    assert rolling_metrics([]) == {"accuracy": None, "f1": None, "n": 0}
    m = rolling_metrics([(1, 1), (0, 0), (1, 0), (0, 1)])
    assert m["accuracy"] == 0.5 and m["f1"] == 0.5 and m["n"] == 4
