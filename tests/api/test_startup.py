"""Self-healing startup: resolve the active model from Redis pointer or active_model.json."""

import pytest
from fastapi.testclient import TestClient

from driftguard import keys
from driftguard.adapters.storage import LocalFSStorage
from driftguard.registry import ModelRegistry
from driftguard.schemas import ActivePointer
from services.serving_api.app.main import create_app
from tests.helpers import payload

pytestmark = pytest.mark.api


def version_served(settings, redis, model_storage, data_storage):
    app = create_app(settings, redis=redis, model_storage=model_storage, data_storage=data_storage)
    with TestClient(app) as c:
        return c.post("/predict", json=payload()).json().get("model_version"), c


def test_loads_active_model_json_without_pointer(settings, redis, seeded, model_storage, data_storage):
    assert version_served(settings, redis, model_storage, data_storage)[0] == "v1"


def test_redis_pointer_takes_precedence(settings, redis, seeded, model_storage, data_storage):
    reg = ModelRegistry(model_storage)
    reg.save_artifact("v2", reg.load_model("v1"))
    redis.set(keys.ACTIVE_VERSION, ActivePointer(version="v2", artifact_path="model_v2.joblib").model_dump_json())
    assert version_served(settings, redis, model_storage, data_storage)[0] == "v2"


@pytest.mark.parametrize(
    "pointer",
    ["{not json", ActivePointer(version="v9", artifact_path="model_v9.joblib").model_dump_json()],
)
def test_bad_pointer_falls_back_to_registry(settings, redis, seeded, model_storage, data_storage, pointer):
    redis.set(keys.ACTIVE_VERSION, pointer)
    assert version_served(settings, redis, model_storage, data_storage)[0] == "v1"


def test_empty_registry_starts_but_returns_503(settings, redis, tmp_path, data_storage):
    app = create_app(settings, redis=redis, model_storage=LocalFSStorage(str(tmp_path / "empty")), data_storage=data_storage)
    with TestClient(app) as c:
        assert c.post("/predict", json=payload()).status_code == 503
        assert c.get("/health/status").json()["model_version"] is None
