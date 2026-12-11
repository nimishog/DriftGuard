"""Versioned model registry: atomic promotion, rejection, rollback reconciliation."""

import os

import pytest

from driftguard.registry import ModelNotFoundError, ModelRegistry
from driftguard.schemas import ModelStatus

pytestmark = pytest.mark.unit

MODEL_A = {"weights": [1, 2, 3]}
MODEL_B = {"weights": [4, 5, 6]}


@pytest.fixture
def registry(model_storage):
    return ModelRegistry(model_storage)


def test_empty_registry(registry):
    assert registry.get_active() is None
    assert registry.history() == []
    assert registry.next_version() == "v1"


def test_save_artifact_is_atomic(registry, model_storage, monkeypatch):
    calls = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda s, d: (calls.append((str(s), str(d))), real(s, d))[1])
    key = registry.save_artifact("v1", MODEL_A)
    assert key == "model_v1.joblib"
    assert any(s.endswith("model_v1.joblib.tmp") and d.endswith("model_v1.joblib") for s, d in calls)
    assert model_storage.list() == ["model_v1.joblib"]


def test_failed_rename_never_exposes_partial_artifact(registry, model_storage, monkeypatch):
    def boom(*_):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        registry.save_artifact("v1", MODEL_A)
    assert not model_storage.exists("model_v1.joblib")


def test_first_promotion(registry):
    active = registry.promote("v1", MODEL_A, validation_score=0.91, trigger_cause="bootstrap")
    assert active.active_version == "v1"
    assert active.previous_version is None
    assert active.artifact_path == "model_v1.joblib"
    assert active.validation_score == 0.91
    [h] = registry.history()
    assert (h.version, h.status, h.trigger_cause) == ("v1", ModelStatus.ACTIVE, "bootstrap")
    assert registry.load_model("v1") == MODEL_A


def test_second_promotion_archives_previous(registry):
    registry.promote("v1", MODEL_A, validation_score=0.91, trigger_cause="bootstrap")
    active = registry.promote(
        "v2", MODEL_B, validation_score=0.89, trigger_cause="drift:amount", champion_score=0.62
    )
    assert (active.active_version, active.previous_version) == ("v2", "v1")
    statuses = {h.version: h.status for h in registry.history()}
    assert statuses == {"v1": ModelStatus.ARCHIVED, "v2": ModelStatus.ACTIVE}
    v2 = registry.history()[-1]
    assert (v2.champion_score, v2.challenger_score) == (0.62, 0.89)
    assert registry.next_version() == "v3"


def test_promotion_writes_active_file_atomically(registry, monkeypatch):
    calls = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda s, d: (calls.append(str(d)), real(s, d))[1])
    registry.promote("v1", MODEL_A, validation_score=0.9, trigger_cause="bootstrap")
    assert any(d.endswith("active_model.json") for d in calls)


def test_reject_leaves_active_untouched(registry, model_storage):
    registry.promote("v1", MODEL_A, validation_score=0.91, trigger_cause="bootstrap")
    before = model_storage.read_bytes("active_model.json")
    entry = registry.reject("v2", challenger_score=0.80, champion_score=0.90, trigger_cause="drift")
    assert entry.status == ModelStatus.REJECTED
    assert model_storage.read_bytes("active_model.json") == before
    assert registry.get_active().active_version == "v1"
    assert registry.history()[-1].version == "v2"
    assert registry.next_version() == "v3"  # rejected versions still consume a number


def test_promote_without_artifact_raises(registry):
    with pytest.raises(ModelNotFoundError):
        registry.promote("v9", None, validation_score=0.9, trigger_cause="x")


def test_promote_existing_artifact_without_model(registry):
    registry.save_artifact("v1", MODEL_A)
    assert registry.promote("v1", validation_score=0.9, trigger_cause="x").active_version == "v1"


def test_load_unknown_model_raises(registry):
    with pytest.raises(ModelNotFoundError):
        registry.load_model("v7")


def test_set_active_for_rollback_reconciliation(registry):
    registry.promote("v1", MODEL_A, validation_score=0.91, trigger_cause="bootstrap")
    registry.reject("v2", challenger_score=0.5, champion_score=0.9, trigger_cause="drift")
    registry.promote("v3", MODEL_B, validation_score=0.88, trigger_cause="drift")
    active = registry.set_active("v1")
    assert (active.active_version, active.previous_version) == ("v1", "v3")
    statuses = {h.version: h.status for h in registry.history()}
    assert statuses == {
        "v1": ModelStatus.ACTIVE,
        "v2": ModelStatus.REJECTED,
        "v3": ModelStatus.ARCHIVED,
    }
    with pytest.raises(ModelNotFoundError):
        registry.set_active("v2")  # rejected candidates have no artifact
