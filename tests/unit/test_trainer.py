"""Ephemeral Trainer lifecycle: train -> gate -> promote / reject, always unlock."""

import json

import httpx
import numpy as np
import pytest
import respx

from driftguard import keys, oracle, streams
from driftguard.adapters.trigger import RetrainJob
from driftguard.events import get_state
from driftguard.locks import RetrainLock
from driftguard.registry import ModelRegistry
from driftguard.schemas import FEATURE_COLUMNS, ActivePointer, ModelStatus, PipelineState
from services.trainer import train as trainer
from tests.helpers import events

pytestmark = pytest.mark.unit
RELOAD_URL = "http://serving-api:8000/internal/reload"


def make_window(data_storage, redis, mode, *, n=250, seed=11, labels="redis"):
    df = oracle.generate_mode(n, mode, seed=seed)
    df.insert(0, "request_id", [f"{mode}-{seed}-{i}" for i in range(n)])
    df["prediction"] = 0
    df["model_version"] = "v1"
    df["ts"] = 1.0
    if labels == "redis":
        streams.log_labels(redis, [{"request_id": r, "label": int(y)} for r, y in zip(df.request_id, df.label, strict=False)])
        df["label"] = np.nan
    elif labels == "none":
        df["label"] = np.nan
    path = f"batches/batch_{mode}_{seed}.parquet"
    data_storage.write_parquet(path, df)
    return path, df


@pytest.fixture
def run(settings, redis, data_storage, model_storage, seeded):
    def _run(path, *, job_id="job-1", target="v2", acquire=True):
        if acquire:
            RetrainLock(redis).acquire(job_id)
        job = RetrainJob(job_id=job_id, target_version=target, window_path=path, trigger_cause="drift:amount")
        return trainer.run(
            job, settings=settings, redis=redis, data_storage=data_storage,
            model_storage=model_storage, http=httpx.Client(),
        )
    return _run


@respx.mock
def test_promotes_challenger_on_severe_concept_drift(run, redis, data_storage, model_storage):
    reload = respx.post(RELOAD_URL).mock(return_value=httpx.Response(200, json={"version": "v2"}))
    ref_before = data_storage.read_parquet("reference.parquet")
    path, window = make_window(data_storage, redis, "severe")

    result = run(path)

    assert result.status == "promoted" and result.version == "v2"
    assert result.challenger_score > result.champion_score
    reg = ModelRegistry(model_storage)
    assert reg.get_active().active_version == "v2"
    assert reg.get_active().previous_version == "v1"
    assert model_storage.exists("model_v2.joblib")
    statuses = {h.version: h.status for h in reg.history()}
    assert statuses == {"v1": ModelStatus.ARCHIVED, "v2": ModelStatus.ACTIVE}
    # live pointer + reload webhook
    ptr = ActivePointer.model_validate_json(redis.get(keys.ACTIVE_VERSION))
    assert (ptr.version, ptr.source) == ("v2", "promotion")
    assert reload.called
    assert json.loads(reload.calls.last.request.read()) == {"version": "v2"}
    # baseline refresh -> reference now reflects the drifted distribution
    ref_after = data_storage.read_parquet("reference.parquet")
    assert list(ref_after.columns) == list(FEATURE_COLUMNS)
    assert ref_after["amount"].mean() > ref_before["amount"].mean() + 20
    assert data_storage.exists("references/reference_v2.parquet")
    # events, lock, cooldown
    assert events(redis, "training_started", tag="DOCKER")
    assert events(redis, "challenger_promoted", tag="GATE")
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert redis.get(keys.LAST_DEPLOY_TS) is not None
    assert get_state(redis) in (PipelineState.HOT_SWAPPING, PipelineState.HEALTHY)


@respx.mock
def test_rejects_challenger_when_champion_still_good(run, redis, data_storage, model_storage):
    reload = respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    active_before = model_storage.read_bytes("active_model.json")
    ref_before = data_storage.read_bytes("reference.parquet")
    path, _ = make_window(data_storage, redis, "normal")

    result = run(path)

    assert result.status == "rejected"
    assert model_storage.read_bytes("active_model.json") == active_before
    assert data_storage.read_bytes("reference.parquet") == ref_before
    last = ModelRegistry(model_storage).history()[-1]
    assert (last.version, last.status) == ("v2", ModelStatus.REJECTED)
    assert last.champion_score is not None and last.challenger_score is not None
    assert not model_storage.exists("model_v2.joblib")
    assert not reload.called
    assert events(redis, "challenger_rejected", tag="GATE")
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert redis.get(keys.LAST_DEPLOY_TS) is not None
    assert get_state(redis) == PipelineState.HEALTHY


@respx.mock
def test_labels_embedded_in_batch_are_used(run, redis, data_storage):
    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    path, _ = make_window(data_storage, redis, "severe", labels="batch")
    assert run(path).status == "promoted"


@respx.mock
def test_unlabelled_rows_are_dropped(run, redis, data_storage):
    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    path, df = make_window(data_storage, redis, "severe", n=400, labels="batch")
    df.loc[df.index[::2], "label"] = np.nan
    data_storage.write_parquet(path, df)
    assert run(path).status == "promoted"


def test_no_labels_fails_gracefully(run, redis, data_storage, model_storage):
    active_before = model_storage.read_bytes("active_model.json")
    path, _ = make_window(data_storage, redis, "severe", labels="none")
    result = run(path)
    assert result.status == "failed"
    assert model_storage.read_bytes("active_model.json") == active_before
    assert events(redis, "training_failed", tag="GATE")
    assert redis.get(keys.RETRAIN_LOCK) is None


def test_lock_released_even_if_training_crashes(run, redis, data_storage, monkeypatch):
    def boom(*a, **k):
        raise MemoryError("OOM mid-epoch")

    monkeypatch.setattr(trainer, "train_model", boom)
    path, _ = make_window(data_storage, redis, "severe")
    assert run(path).status == "failed"
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert get_state(redis) == PipelineState.HEALTHY


@respx.mock
def test_does_not_release_a_lock_owned_by_another_job(run, redis, data_storage):
    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    RetrainLock(redis).acquire("someone-else")
    path, _ = make_window(data_storage, redis, "severe")
    run(path, job_id="job-1", acquire=False)
    assert redis.get(keys.RETRAIN_LOCK) == "someone-else"


@respx.mock
def test_reconciles_registry_after_api_rollback(run, redis, data_storage, model_storage):
    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    reg = ModelRegistry(model_storage)
    reg.promote("v2", reg.load_model("v1"), validation_score=0.8, trigger_cause="test")
    # operator rolled back to v1 via the API (Redis pointer only; registry is :ro there)
    redis.set(keys.ACTIVE_VERSION, ActivePointer(version="v1", artifact_path="model_v1.joblib", source="rollback").model_dump_json())
    path, _ = make_window(data_storage, redis, "severe")

    result = run(path, target="v3")

    assert result.version == "v3" and result.status == "promoted"
    active = reg.get_active()
    assert (active.active_version, active.previous_version) == ("v3", "v1")


@respx.mock
def test_reload_webhook_failure_still_promotes(run, redis, data_storage, model_storage):
    respx.post(RELOAD_URL).mock(return_value=httpx.Response(500))
    path, _ = make_window(data_storage, redis, "severe")
    result = run(path)
    assert result.status == "promoted"
    assert ModelRegistry(model_storage).get_active().active_version == "v2"
    assert redis.get(keys.RETRAIN_LOCK) is None


@respx.mock
def test_existing_target_version_is_not_overwritten(run, redis, data_storage, model_storage):
    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    path, _ = make_window(data_storage, redis, "severe")
    assert run(path, target="v1").version == "v2"


@respx.mock
def test_waits_for_delayed_labels(settings, redis, data_storage, model_storage, seeded):
    import threading

    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    df = oracle.generate_mode(250, "severe", seed=21)
    df.insert(0, "request_id", [f"late-{i}" for i in range(len(df))])
    labels = [{"request_id": r, "label": int(y)} for r, y in zip(df.request_id, df.label, strict=True)]
    df["label"] = np.nan
    data_storage.write_parquet("batches/late.parquet", df)
    threading.Timer(0.3, lambda: streams.log_labels(redis, labels)).start()  # ground truth arrives late
    RetrainLock(redis).acquire("job-late")
    job = RetrainJob(job_id="job-late", target_version="v2", window_path="batches/late.parquet")
    result = trainer.run(job, settings=settings.__class__(**{**settings.__dict__, "label_wait_seconds": 3.0}),
                         redis=redis, data_storage=data_storage, model_storage=model_storage, http=httpx.Client())
    assert result.status == "promoted"


def test_failed_run_uses_short_backoff_not_full_cooldown(run, redis, data_storage, settings):
    from driftguard.locks import Cooldown

    path, _ = make_window(data_storage, redis, "severe", labels="none")
    assert run(path).status == "failed"
    remaining = Cooldown(redis, settings.cooldown_seconds).remaining()
    assert 0 < remaining <= settings.failure_cooldown_seconds + 1


@respx.mock
def test_completed_run_uses_full_cooldown(run, redis, data_storage, settings):
    from driftguard.locks import Cooldown

    respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    path, _ = make_window(data_storage, redis, "severe")
    run(path)
    assert Cooldown(redis, settings.cooldown_seconds).remaining() > settings.cooldown_seconds - 5


@respx.mock
def test_reload_webhook_sends_admin_key(redis, data_storage, model_storage, seeded, settings):
    route = respx.post(RELOAD_URL).mock(return_value=httpx.Response(200))
    path, _ = make_window(data_storage, redis, "severe")
    RetrainLock(redis).acquire("job-k")
    secured = settings.__class__(**{**settings.__dict__, "admin_key": "k3y"})
    trainer.run(RetrainJob(job_id="job-k", target_version="v2", window_path=path), settings=secured, redis=redis,
                data_storage=data_storage, model_storage=model_storage, http=httpx.Client())
    assert route.calls.last.request.headers["X-DriftGuard-Key"] == "k3y"
