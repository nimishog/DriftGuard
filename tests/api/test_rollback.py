"""POST /internal/rollback — one-click rollback through the same atomic swap."""

import pytest

from driftguard import keys
from driftguard.registry import ModelRegistry
from driftguard.schemas import ActivePointer
from tests.helpers import events, payload

pytestmark = pytest.mark.api


@pytest.fixture
def on_v2(client, model_storage):
    reg = ModelRegistry(model_storage)
    reg.promote("v2", reg.load_model("v1"), validation_score=0.9, trigger_cause="test")
    assert client.post("/internal/reload", json={"version": "v2"}).status_code == 200
    return client


def test_rollback_to_previous_version(on_v2, redis, model_storage):
    active_file = model_storage.read_bytes("active_model.json")
    r = on_v2.post("/internal/rollback", json={"version": "v1"})
    assert r.status_code == 200
    assert (r.json()["version"], r.json()["previous_version"]) == ("v1", "v2")
    assert on_v2.post("/predict", json=payload()).json()["model_version"] == "v1"
    ptr = ActivePointer.model_validate_json(redis.get(keys.ACTIVE_VERSION))
    assert (ptr.version, ptr.source) == ("v1", "rollback")
    assert events(redis, "model_rollback", tag="SERVE")
    # the API never writes the read-only registry
    assert model_storage.read_bytes("active_model.json") == active_file


def test_rollback_unknown_version_is_404(on_v2):
    assert on_v2.post("/internal/rollback", json={"version": "v42"}).status_code == 404


def test_rollback_to_active_version_is_409(on_v2):
    assert on_v2.post("/internal/rollback", json={"version": "v2"}).status_code == 409


def test_rollback_requires_version(on_v2):
    assert on_v2.post("/internal/rollback", json={}).status_code == 422
