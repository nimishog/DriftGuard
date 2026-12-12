"""Shared fixtures for unit + API tests (no Docker required)."""

from __future__ import annotations

import fakeredis
import pytest

from driftguard.adapters.storage import LocalFSStorage
from driftguard.config import Settings


@pytest.fixture
def redis():
    """In-memory Redis (streams, pub/sub, Lua) with decode_responses=True like production."""
    return fakeredis.FakeRedis(server=fakeredis.FakeServer(), decode_responses=True)


@pytest.fixture
def data_storage(tmp_path):
    return LocalFSStorage(str(tmp_path / "data"))


@pytest.fixture
def model_storage(tmp_path):
    return LocalFSStorage(str(tmp_path / "models"))


@pytest.fixture
def settings(tmp_path):
    return Settings(
        redis_url="redis://fake:6379/0",
        api_url="http://serving-api:8000",
        data_dir=str(tmp_path / "data"),
        models_dir=str(tmp_path / "models"),
        window_size=200,
        cooldown_seconds=60,
        lock_ttl_seconds=600,
        label_wait_seconds=0.5,
    )


@pytest.fixture
def seeded(data_storage, model_storage):
    """Bootstrap baseline data + Champion v1 (small sizes for speed)."""
    from services.bootstrap.seed import seed

    return seed(data_storage, model_storage, n_train=2000, n_reference=500, random_state=7)


@pytest.fixture
def app(settings, redis, seeded, data_storage, model_storage):
    from services.serving_api.app.main import create_app

    return create_app(
        settings, redis=redis, model_storage=model_storage, data_storage=data_storage
    )


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c
