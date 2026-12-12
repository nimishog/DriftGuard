"""Near-$0 cloud mode: adapter selection, inline drift evaluation, pointer polling."""

from unittest.mock import MagicMock

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from driftguard import keys, oracle
from driftguard.adapters.storage import LocalFSStorage, R2Storage, build_storages
from driftguard.adapters.trigger import RetrainTriggerAdapter
from driftguard.config import Settings
from driftguard.registry import ModelRegistry
from driftguard.schemas import ActivePointer
from services.serving_api.app.main import create_app
from tests.helpers import payload, row_payload

pytestmark = pytest.mark.api


def test_build_storages_local(tmp_path):
    d, m = build_storages(Settings(data_dir=str(tmp_path / "d"), models_dir=str(tmp_path / "m")))
    assert isinstance(d, LocalFSStorage) and isinstance(m, LocalFSStorage)


def test_build_storages_cloud(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="driftguard")
        d, m = build_storages(Settings(mode="cloud", r2_bucket="driftguard", r2_access_key_id="k", r2_secret_access_key="s"))
        assert isinstance(d, R2Storage) and isinstance(m, R2Storage)
        d.write_bytes("x", b"1")
        assert not m.exists("x")


@pytest.fixture
def cloud_app(tmp_path, redis, seeded, model_storage, data_storage):
    trig = MagicMock(spec=RetrainTriggerAdapter)
    trig.trigger.return_value = {"dispatched": True}
    s = Settings(mode="cloud", inline_eval_every=200, label_check_seconds=0, data_dir=str(tmp_path / "data"), models_dir=str(tmp_path / "models"))
    app = create_app(s, redis=redis, model_storage=model_storage, data_storage=data_storage, trigger=trig)
    return app, trig


def test_inline_drift_evaluation_triggers_retrain(cloud_app, redis):
    app, trig = cloud_app
    df = oracle.generate_mode(200, "severe", seed=3)
    with TestClient(app) as c:
        rids = [c.post("/predict", json=row_payload(row)).json()["request_id"] for _, row in df.iterrows()]
        assert redis.get(keys.DRIFT_LATEST) is not None
        trig.trigger.assert_not_called()  # no ground truth yet: parked, nothing spent
        c.post("/feedback", json={"items": [{"request_id": r, "label": int(y)} for r, y in zip(rids, df["label"], strict=True)]})
        c.post("/predict", json=payload())  # next request re-checks parked windows
    trig.trigger.assert_called_once()
    assert redis.get(keys.RETRAIN_LOCK) is not None


def test_pointer_poll_hot_swaps(cloud_app, redis, model_storage):
    app, _ = cloud_app
    reg = ModelRegistry(model_storage)
    reg.save_artifact("v2", reg.load_model("v1"))
    with TestClient(app) as c:
        redis.set(keys.ACTIVE_VERSION, ActivePointer(version="v2", artifact_path="model_v2.joblib").model_dump_json())
        app.state.sync_pointer()
        assert c.post("/predict", json=payload()).json()["model_version"] == "v2"
