"""GET /metrics/drift — Statistical Drift Charts backing endpoint."""

import json

import pytest

from driftguard import keys, oracle
from driftguard.drift import evaluate_window
from driftguard.schemas import FEATURE_COLUMNS

pytestmark = pytest.mark.api


def store_windows(redis, n=3):
    """Write drift telemetry exactly as the monitor does (contract in docs/CONTRACTS.md)."""
    ref = oracle.generate(1000, seed=1)[list(FEATURE_COLUMNS)]
    reports = []
    for i in range(n):
        mode = "severe" if i == n - 1 else "normal"
        rep = evaluate_window(ref, oracle.generate_mode(200, mode, seed=10 + i), window_id=f"w{i}")
        reports.append(rep)
        redis.set(keys.DRIFT_LATEST, rep.model_dump_json())
        for f, fd in rep.features.items():
            redis.lpush(keys.drift_history_key(f), json.dumps(
                {"ts": rep.ts + i, "window_id": rep.window_id, "value": fd.value, "breached": fd.breached}))
    return reports


def test_empty_state(client):
    body = client.get("/metrics/drift", params={"feature": "amount"}).json()
    assert body["feature"] == "amount"
    assert body["features"] == list(FEATURE_COLUMNS)
    assert body["method"] == "ks"
    assert body["threshold"] == pytest.approx(0.05 / 4)  # Bonferroni across 4 KS features
    assert body["latest"] is None and body["trend"] == [] and body["histogram"] is None


def test_histogram_and_trend(client, redis):
    reports = store_windows(redis)
    body = client.get("/metrics/drift", params={"feature": "amount"}).json()
    assert body["histogram"] == reports[-1].features["amount"].histogram.model_dump()
    assert [p["window_id"] for p in body["trend"]] == ["w0", "w1", "w2"]  # oldest -> newest
    assert body["trend"][-1]["breached"] is True
    assert body["latest"]["p_value"] == pytest.approx(reports[-1].features["amount"].p_value)


def test_psi_feature_reports_psi_threshold(client, redis):
    store_windows(redis)
    body = client.get("/metrics/drift", params={"feature": "channel"}).json()
    assert body["method"] == "psi" and body["threshold"] == 0.25


def test_default_feature_and_unknown_feature(client):
    assert client.get("/metrics/drift").json()["feature"] == "amount"
    assert client.get("/metrics/drift", params={"feature": "shoe_size"}).status_code == 404
