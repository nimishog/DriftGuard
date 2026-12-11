"""Bootstrap: baseline data + Champion v1."""

import pytest

from driftguard.registry import ModelRegistry
from driftguard.schemas import FEATURE_COLUMNS, ModelStatus
from services.bootstrap.seed import seed

pytestmark = pytest.mark.unit


def test_seed_writes_feature_store_and_registry(data_storage, model_storage):
    active = seed(data_storage, model_storage, n_train=1500, n_reference=400, random_state=1)
    train = data_storage.read_parquet("baseline_train.parquet")
    ref = data_storage.read_parquet("reference.parquet")
    assert len(train) == 1500 and "label" in train.columns
    assert len(ref) == 400 and list(ref.columns) == list(FEATURE_COLUMNS)
    assert data_storage.exists("references/reference_v1.parquet")
    assert active.active_version == "v1" and active.validation_score >= 0.85
    [h] = ModelRegistry(model_storage).history()
    assert (h.version, h.status, h.trigger_cause) == ("v1", ModelStatus.ACTIVE, "bootstrap")


def test_seed_is_idempotent_unless_forced(data_storage, model_storage):
    first = seed(data_storage, model_storage, n_train=500, n_reference=100)
    assert seed(data_storage, model_storage, n_train=500, n_reference=100).promoted_at == first.promoted_at
    forced = seed(data_storage, model_storage, n_train=500, n_reference=100, force=True)
    assert forced.promoted_at >= first.promoted_at
    assert len(ModelRegistry(model_storage).history()) == 1
