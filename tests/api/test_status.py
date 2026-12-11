"""GET /health/status — System Status Banner backing endpoint."""

import pytest
import redis as redis_lib
from fastapi.testclient import TestClient

from driftguard import keys
from driftguard.events import set_state
from driftguard.locks import Cooldown, RetrainLock
from driftguard.schemas import PipelineState
from services.serving_api.app.main import create_app
from tests.helpers import payload

pytestmark = pytest.mark.api


def test_status_shape(client):
    s = client.get("/health/status").json()
    for k in ["status", "model_version", "pipeline_state", "validation_score", "live_metrics",
              "latency_ms", "lock", "cooldown_remaining", "redis"]:
        assert k in s
    assert s["model_version"] == "v1"
    assert s["pipeline_state"] == "Healthy"
    assert s["validation_score"] >= 0.85
    assert s["redis"] == "up"
    assert s["lock"] == {"held": False, "holder": None, "ttl": None}


def test_latency_percentiles(client):
    for _ in range(5):
        client.post("/predict", json=payload())
    lat = client.get("/health/status").json()["latency_ms"]
    assert lat["count"] == 5 and lat["p50"] > 0 and lat["p95"] >= lat["p50"]


def test_reflects_control_plane_state(client, redis):
    set_state(redis, PipelineState.RETRAINING)
    RetrainLock(redis).acquire("job-9")
    Cooldown(redis, 60).mark()
    s = client.get("/health/status").json()
    assert s["pipeline_state"] == "Retraining"
    assert s["lock"]["held"] is True and s["lock"]["holder"] == "job-9"
    assert 0 < s["cooldown_remaining"] <= 60


def test_status_when_redis_down(settings, seeded, model_storage, data_storage):
    dead = redis_lib.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.05, decode_responses=True)
    with TestClient(create_app(settings, redis=dead, model_storage=model_storage, data_storage=data_storage)) as c:
        r = c.get("/health/status")
    assert r.status_code == 200 and r.json()["redis"] == "down"
