"""POST /predict — hot path + non-blocking telemetry."""

import logging
from unittest.mock import patch

import pytest
import redis as redis_lib
from fastapi.testclient import TestClient

from driftguard import keys
from driftguard.metrics import PREDICTION_LATENCY
from driftguard.schemas import FEATURE_COLUMNS
from services.serving_api.app.main import create_app
from tests.helpers import payload, stream_records

pytestmark = pytest.mark.api


def test_predict_returns_prediction_and_version(client):
    r = client.post("/predict", json=payload())
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"prediction", "probability", "model_version", "request_id", "latency_ms"}
    assert body["prediction"] in (0, 1)
    assert 0.0 <= body["probability"] <= 1.0
    assert body["model_version"] == "v1"
    assert body["request_id"]
    assert body["latency_ms"] >= 0


def test_request_id_is_echoed(client):
    assert client.post("/predict", json=payload(request_id="abc")).json()["request_id"] == "abc"


@pytest.mark.parametrize(
    "bad", [{"amount": None}, {"channel": "carrier-pigeon"}, {"hour": 25}, {"balance": "lots"}]
)
def test_invalid_payload_is_422(client, bad):
    assert client.post("/predict", json=payload(**bad)).status_code == 422


def test_features_are_logged_to_stream_in_background(client, redis):
    body = client.post("/predict", json=payload(request_id="r1")).json()
    [rec] = stream_records(redis)
    assert rec["request_id"] == "r1"
    assert rec["features"] == {k: payload()[k] for k in FEATURE_COLUMNS}
    assert rec["prediction"] == body["prediction"]
    assert rec["model_version"] == "v1"
    assert "latency_ms" in rec and "ts" in rec
    assert redis.get(keys.pred_key("r1")) == str(body["prediction"])


def test_stream_uses_configured_approximate_maxlen(client, redis, settings):
    with patch.object(redis, "xadd", wraps=redis.xadd) as spy:
        client.post("/predict", json=payload())
    _, kw = spy.call_args
    assert kw["maxlen"] == settings.stream_maxlen and kw["approximate"] is True


def test_inference_survives_redis_outage(settings, seeded, model_storage, data_storage, caplog):
    dead = redis_lib.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.05, decode_responses=True)
    app = create_app(settings, redis=dead, model_storage=model_storage, data_storage=data_storage)
    with caplog.at_level(logging.WARNING), TestClient(app) as c:
        r = c.post("/predict", json=payload())
    assert r.status_code == 200 and r.json()["model_version"] == "v1"
    assert any("redis" in rec.getMessage().lower() for rec in caplog.records)


def test_latency_histogram_observed(client):
    before = PREDICTION_LATENCY._sum.get(), sum(b.get() for b in PREDICTION_LATENCY._buckets)
    client.post("/predict", json=payload())
    after_count = sum(b.get() for b in PREDICTION_LATENCY._buckets)
    assert after_count == before[1] + 1
