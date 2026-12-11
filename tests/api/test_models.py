"""GET /models — Champion vs Challenger & Registry panel."""

import pytest

from driftguard.registry import ModelRegistry

pytestmark = pytest.mark.api


def test_initial_registry(client):
    body = client.get("/models").json()
    assert body["active_version"] == "v1"
    [m] = body["models"]
    assert m["version"] == "v1" and m["status"] == "Active" and m["is_active"] is True
    assert m["trigger_cause"] == "bootstrap"
    assert body["latest_run"]["version"] == "v1"


def test_registry_after_reject_and_promote(client, model_storage):
    reg = ModelRegistry(model_storage)
    reg.reject("v2", challenger_score=0.70, champion_score=0.88, trigger_cause="drift:amount")
    reg.promote("v3", reg.load_model("v1"), validation_score=0.91, champion_score=0.64, trigger_cause="drift:amount")
    client.post("/internal/reload", json={"version": "v3"})
    body = client.get("/models").json()
    assert [m["version"] for m in body["models"]] == ["v1", "v2", "v3"]
    assert [m["status"] for m in body["models"]] == ["Archived", "Rejected", "Active"]
    latest = body["latest_run"]
    assert (latest["version"], latest["champion_score"], latest["challenger_score"]) == ("v3", 0.64, 0.91)


def test_registry_view_follows_rollback_pointer(client, model_storage):
    reg = ModelRegistry(model_storage)
    reg.promote("v2", reg.load_model("v1"), validation_score=0.9, trigger_cause="drift")
    client.post("/internal/reload", json={"version": "v2"})
    client.post("/internal/rollback", json={"version": "v1"})
    body = client.get("/models").json()
    assert body["active_version"] == "v1"
    by_v = {m["version"]: m for m in body["models"]}
    assert by_v["v1"]["status"] == "Active" and by_v["v1"]["is_active"]
    assert by_v["v2"]["status"] == "Archived" and not by_v["v2"]["is_active"]
