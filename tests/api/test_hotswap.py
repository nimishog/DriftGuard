"""Zero-downtime hot-swap: /internal/reload + HotSwapManager concurrency."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from driftguard import keys
from driftguard.events import get_state
from driftguard.metrics import ACTIVE_MODEL_VERSION, MODEL_SWAP_DURATION
from driftguard.registry import ModelRegistry
from driftguard.schemas import ActivePointer, PipelineState
from services.serving_api.app.hotswap import HotSwapManager, IncompatibleModelError
from tests.helpers import BrokenModel, TaggedModel, events, payload

pytestmark = pytest.mark.api


@pytest.fixture
def registry(model_storage, seeded):
    return ModelRegistry(model_storage)


def test_reload_swaps_to_new_version(client, registry, redis):
    registry.promote("v2", registry.load_model("v1"), validation_score=0.9, trigger_cause="test")
    r = client.post("/internal/reload", json={"version": "v2"})
    assert r.status_code == 200
    body = r.json()
    assert (body["version"], body["previous_version"]) == ("v2", "v1")
    assert body["duration_ms"] >= 0
    assert client.post("/predict", json=payload()).json()["model_version"] == "v2"
    ptr = ActivePointer.model_validate_json(redis.get(keys.ACTIVE_VERSION))
    assert ptr.version == "v2"
    assert events(redis, "model_reloaded", tag="SERVE")
    assert MODEL_SWAP_DURATION._value.get() > 0
    assert ACTIVE_MODEL_VERSION._value.get() == 2
    assert get_state(redis) == PipelineState.HEALTHY


def test_reload_without_version_follows_registry(client, registry):
    registry.promote("v2", registry.load_model("v1"), validation_score=0.9, trigger_cause="test")
    assert client.post("/internal/reload", json={}).json()["version"] == "v2"


def test_reload_unknown_version_is_404_and_keeps_serving(client):
    assert client.post("/internal/reload", json={"version": "v9"}).status_code == 404
    assert client.post("/predict", json=payload()).json()["model_version"] == "v1"


def test_incompatible_model_is_rejected_by_warmup(client, registry, redis):
    registry.save_artifact("v2", BrokenModel())
    r = client.post("/internal/reload", json={"version": "v2"})
    assert r.status_code == 409
    assert client.post("/predict", json=payload()).json()["model_version"] == "v1"
    assert events(redis, "reload_failed", tag="SERVE")


def test_concurrent_requests_during_swap_never_fail(client, registry):
    registry.promote("v2", registry.load_model("v1"), validation_score=0.9, trigger_cause="test")

    def hit(_):
        r = client.post("/predict", json=payload())
        return r.status_code, r.json().get("model_version")

    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(hit, i) for i in range(200)]
        time.sleep(0.05)
        assert client.post("/internal/reload", json={"version": "v2"}).status_code == 200
        results = [f.result() for f in futures]
    assert all(code == 200 for code, _ in results)
    assert {v for _, v in results} <= {"v1", "v2"}


# --- HotSwapManager unit-level guarantees --------------------------------------
@pytest.fixture
def manager(registry):
    registry.save_artifact("t1", TaggedModel("t1"))
    registry.save_artifact("t2", TaggedModel("t2"))
    m = HotSwapManager(registry, warmup_rows=[payload()])
    m.reload("t1")
    return m


def test_snapshot_pairs_model_with_its_version(manager):
    stop = threading.Event()
    mismatches = []

    def reader():
        while not stop.is_set():
            model, version = manager.snapshot()
            if model.tag != version:
                mismatches.append((model.tag, version))
            time.sleep(0)  # yield the GIL so the swapper makes progress

    readers = [threading.Thread(target=reader) for _ in range(8)]
    for t in readers:
        t.start()
    for i in range(50):
        manager.reload("t2" if i % 2 == 0 else "t1")
    stop.set()
    for t in readers:
        t.join()
    assert mismatches == []


def test_model_is_loaded_outside_the_swap_lock(manager, registry, monkeypatch):
    """Deserialisation must not wait on the RLock: only the pointer swap takes it."""
    loaded = threading.Event()
    real_load = registry.load_model

    def tracking_load(version):
        loaded.set()
        return real_load(version)

    monkeypatch.setattr(registry, "load_model", tracking_load)
    holding = threading.Event()
    release = threading.Event()

    def hold_lock():
        with manager.lock:
            holding.set()
            release.wait(5)

    holder = threading.Thread(target=hold_lock)
    holder.start()
    holding.wait(2)
    swapper = threading.Thread(target=manager.reload, args=("t2",))
    swapper.start()
    assert loaded.wait(2), "load_model blocked on the swap lock"
    assert manager.version == "t1"  # swap itself still waits for the lock
    release.set()
    swapper.join(5)
    holder.join(5)
    assert manager.version == "t2"


def test_warmup_failure_raises_and_keeps_old_model(manager, registry):
    registry.save_artifact("bad", BrokenModel())
    with pytest.raises(IncompatibleModelError):
        manager.reload("bad")
    assert manager.version == "t1"
