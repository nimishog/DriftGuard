"""Admin-key protection of control endpoints + Redis command budget controls."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from driftguard.config import Settings
from driftguard.events import EventBus
from driftguard.registry import ModelRegistry
from services.serving_api.app.main import create_app
from tests.helpers import payload

pytestmark = pytest.mark.api
KEY = "s3cret-admin-key"
H = {"X-DriftGuard-Key": KEY}


def app_with(tmp_path, redis, model_storage, data_storage, **kw):
    s = Settings(data_dir=str(tmp_path / "data"), models_dir=str(tmp_path / "models"), **kw)
    return create_app(s, redis=redis, model_storage=model_storage, data_storage=data_storage)


@pytest.fixture
def secured(tmp_path, redis, seeded, model_storage, data_storage):
    reg = ModelRegistry(model_storage)
    reg.save_artifact("v2", reg.load_model("v1"))
    with TestClient(app_with(tmp_path, redis, model_storage, data_storage, admin_key=KEY)) as c:
        yield c


# -- #1 admin key ----------------------------------------------------------------
@pytest.mark.parametrize("method,path,body", [
    ("post", "/internal/reload", {"version": "v2"}),
    ("post", "/internal/rollback", {"version": "v2"}),
    ("post", "/simulate/batch", {"mode": "normal", "n": 5}),
])
def test_control_endpoints_require_the_key(secured, method, path, body):
    assert getattr(secured, method)(path, json=body).status_code == 401
    r = getattr(secured, method)(path, json=body, headers={"X-DriftGuard-Key": "wrong"})
    assert r.status_code == 401 and r.headers["www-authenticate"] == "DriftGuard-Key"
    assert getattr(secured, method)(path, json=body, headers=H).status_code in (200, 202)


@pytest.mark.parametrize("path", ["/health/status", "/models", "/metrics/drift", "/metrics"])
def test_read_endpoints_stay_public(secured, path):
    assert secured.get(path).status_code == 200


def test_predict_and_feedback_stay_public(secured):
    rid = secured.post("/predict", json=payload()).json()["request_id"]
    assert secured.post("/feedback", json={"items": [{"request_id": rid, "label": 1}]}).status_code == 200


def test_no_key_configured_means_open(client):
    assert client.post("/simulate/batch", json={"mode": "normal", "n": 5}).status_code == 202


# -- #2 redis budget ---------------------------------------------------------------
def test_status_redis_reads_are_cached(tmp_path, redis, seeded, model_storage, data_storage):
    app = app_with(tmp_path, redis, model_storage, data_storage, status_cache_seconds=60)
    with TestClient(app) as c, patch.object(redis, "lrange", wraps=redis.lrange) as spy:
        for _ in range(10):
            assert c.get("/health/status").json()["redis"] == "up"
    assert spy.call_count == 1


def test_status_cache_still_reports_live_model_version(tmp_path, redis, seeded, model_storage, data_storage):
    reg = ModelRegistry(model_storage)
    reg.save_artifact("v2", reg.load_model("v1"))
    app = app_with(tmp_path, redis, model_storage, data_storage, status_cache_seconds=60)
    with TestClient(app) as c:
        assert c.get("/health/status").json()["model_version"] == "v1"
        c.post("/internal/reload", json={"version": "v2"})
        assert c.get("/health/status").json()["model_version"] == "v2"  # version is in-memory, never cached


def test_sse_poll_interval_limits_redis_reads(tmp_path, redis, seeded, model_storage, data_storage):
    app = app_with(tmp_path, redis, model_storage, data_storage, sse_poll_seconds=0.5)
    calls = []
    real = EventBus.read
    with patch.object(EventBus, "read", lambda self, *a, **k: (calls.append(1), real(self, *a, **k))[1]), TestClient(app) as c:
        c.get("/events/stream", params={"last_id": "0", "timeout": 1.0, "limit": 10})
    assert len(calls) <= 4  # ~1 s idle / 0.5 s interval (+ initial read); 0.25 s would be ~5+
