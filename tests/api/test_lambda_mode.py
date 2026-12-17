"""AWS Lambda mode (DRIFTGUARD_MODE=lambda).

Lambda freezes the execution environment as soon as a response is returned, so:
  1. telemetry must be written synchronously (BackgroundTasks may never run),
  2. there is no background pointer-poller thread; the live pointer is checked on
     requests, throttled by ``pointer_check_seconds``,
  3. SSE streams are bounded by ``sse_max_seconds`` (the client resumes via last_id).
Storage is plain S3 (no custom endpoint) and retraining goes through GitHub Actions.
"""

import threading
import time
from unittest.mock import MagicMock

import boto3
import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from moto import mock_aws

from driftguard import keys, oracle
from driftguard.adapters.storage import R2Storage, build_storages
from driftguard.adapters.trigger import GitHubDispatchTrigger, RetrainTriggerAdapter, build_trigger
from driftguard.config import Settings
from driftguard.events import EventBus
from driftguard.registry import ModelRegistry
from driftguard.schemas import ActivePointer
from services.serving_api.app.main import create_app
from tests.helpers import payload, row_payload, stream_records

pytestmark = pytest.mark.api


def lambda_settings(tmp_path, **kw):
    return Settings(mode="lambda", data_dir=str(tmp_path / "data"), models_dir=str(tmp_path / "models"), **kw)


@pytest.fixture
def make_app(tmp_path, redis, seeded, model_storage, data_storage):
    def _make(**kw):
        trig = MagicMock(spec=RetrainTriggerAdapter)
        trig.trigger.return_value = {"dispatched": True}
        app = create_app(lambda_settings(tmp_path, **kw), redis=redis, model_storage=model_storage,
                         data_storage=data_storage, trigger=trig)
        return app, trig
    return _make


# -- adapters -------------------------------------------------------------------
def test_lambda_settings_from_env(monkeypatch):
    monkeypatch.setenv("DRIFTGUARD_MODE", "lambda")
    monkeypatch.setenv("DRIFTGUARD_S3_BUCKET", "dg-bucket")
    monkeypatch.setenv("DRIFTGUARD_POINTER_CHECK_SECONDS", "2.5")
    monkeypatch.setenv("DRIFTGUARD_SSE_MAX_SECONDS", "50")
    s = Settings.from_env()
    assert (s.mode, s.s3_bucket, s.pointer_check_seconds, s.sse_max_seconds) == ("lambda", "dg-bucket", 2.5, 50.0)


def test_lambda_storage_is_plain_s3(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="driftguard-lambda")
        d, m = build_storages(Settings(mode="lambda", s3_bucket="driftguard-lambda"))
        assert isinstance(d, R2Storage) and isinstance(m, R2Storage)
        assert d.client.meta.endpoint_url.endswith("amazonaws.com")  # real S3, not R2
        d.write_bytes("x", b"1")
        assert d.exists("x") and not m.exists("x")


def test_lambda_retrains_via_github_actions():
    assert isinstance(build_trigger(Settings(mode="lambda", github_repo="me/r", github_token="t")), GitHubDispatchTrigger)


# -- 1. synchronous telemetry ---------------------------------------------------
def test_telemetry_is_written_before_the_response(make_app, redis, monkeypatch):
    added = []
    real_add = BackgroundTasks.add_task
    monkeypatch.setattr(BackgroundTasks, "add_task", lambda self, fn, *a, **k: (added.append(fn), real_add(self, fn, *a, **k)))
    app, _ = make_app()
    with TestClient(app) as c:
        body = c.post("/predict", json=payload(request_id="lam-1")).json()
    assert added == []  # nothing deferred: Lambda may freeze before background work runs
    [rec] = stream_records(redis)
    assert rec["request_id"] == "lam-1" and rec["model_version"] == body["model_version"]


def test_local_mode_still_uses_background_tasks(settings, redis, seeded, model_storage, data_storage, monkeypatch):
    added = []
    real_add = BackgroundTasks.add_task
    monkeypatch.setattr(BackgroundTasks, "add_task", lambda self, fn, *a, **k: (added.append(fn), real_add(self, fn, *a, **k)))
    with TestClient(create_app(settings, redis=redis, model_storage=model_storage, data_storage=data_storage)) as c:
        c.post("/predict", json=payload())
    assert len(added) == 1


def test_inline_drift_evaluation_runs_in_request(make_app, redis):
    app, trig = make_app(inline_eval_every=200, label_check_seconds=0)
    df = oracle.generate_mode(200, "severe", seed=3)
    with TestClient(app) as c:
        rids = [c.post("/predict", json=row_payload(row)).json()["request_id"] for _, row in df.iterrows()]
        assert redis.get(keys.DRIFT_LATEST) is not None
        c.post("/feedback", json={"items": [{"request_id": r, "label": int(y)} for r, y in zip(rids, df["label"], strict=True)]})
        c.post("/predict", json=payload())
    trig.trigger.assert_called_once()


# -- 2. no poller thread; throttled per-request pointer check ---------------------
def test_no_background_poller_thread(make_app):
    app, _ = make_app()
    with TestClient(app):
        assert not [t for t in threading.enumerate() if t.name == "pointer-poller" and t.is_alive()]


def test_pointer_is_adopted_on_request(make_app, redis, model_storage):
    reg = ModelRegistry(model_storage)
    reg.save_artifact("v2", reg.load_model("v1"))
    app, _ = make_app(pointer_check_seconds=0)
    with TestClient(app) as c:
        assert c.post("/predict", json=payload()).json()["model_version"] == "v1"
        redis.set(keys.ACTIVE_VERSION, ActivePointer(version="v2", artifact_path="model_v2.joblib").model_dump_json())
        assert c.post("/predict", json=payload()).json()["model_version"] == "v2"


def test_pointer_check_is_throttled(make_app, monkeypatch):
    app, _ = make_app(pointer_check_seconds=60)
    with TestClient(app) as c:
        ctx = app.state.ctx
        calls = []
        real = ctx.read_pointer
        monkeypatch.setattr(ctx, "read_pointer", lambda: (calls.append(1), real())[1])
        for _ in range(20):
            c.post("/predict", json=payload())
    assert len(calls) <= 1


def test_pointer_check_failure_never_breaks_inference(make_app, monkeypatch):
    app, _ = make_app(pointer_check_seconds=0)
    with TestClient(app) as c:
        monkeypatch.setattr(app.state.ctx, "read_pointer", MagicMock(side_effect=RuntimeError("upstash down")))
        assert c.post("/predict", json=payload()).status_code == 200


# -- 3. bounded SSE -------------------------------------------------------------
def test_sse_stream_is_bounded(make_app, redis):
    app, _ = make_app(sse_max_seconds=1)
    EventBus(redis).publish("STREAM", "window_evaluated", "w0")
    with TestClient(app) as c:
        t = time.monotonic()
        r = c.get("/events/stream")  # no limit / timeout: only sse_max_seconds ends it
        assert time.monotonic() - t < 5
    assert r.status_code == 200 and "w0" in r.text


# -- simulator on Lambda --------------------------------------------------------
def test_simulation_completes_before_the_response(make_app, redis, monkeypatch):
    added = []
    real_add = BackgroundTasks.add_task
    monkeypatch.setattr(BackgroundTasks, "add_task", lambda self, fn, *a, **k: (added.append(fn), real_add(self, fn, *a, **k)))
    app, _ = make_app()
    with TestClient(app) as c:
        assert c.post("/simulate/batch", json={"mode": "severe", "n": 60, "seed": 1}).status_code == 202
    assert added == []  # nothing left for a frozen Lambda to (not) run
    assert redis.xlen(keys.FEATURE_STREAM) == 60 and redis.xlen(keys.LABEL_STREAM) == 60


def test_simulation_redis_writes_are_pipelined(make_app, redis):
    app, _ = make_app()
    from unittest.mock import patch

    with TestClient(app) as c, patch.object(redis, "xadd", wraps=redis.xadd) as direct:
        c.post("/simulate/batch", json={"mode": "normal", "n": 50, "seed": 2})
    assert direct.call_count <= 3  # only pipeline-event XADDs; per-sample writes go through one pipeline


def test_severe_simulation_retrains_end_to_end_on_lambda(make_app, redis):
    app, trig = make_app(inline_eval_every=200, label_check_seconds=0)
    with TestClient(app) as c:
        c.post("/simulate/batch", json={"mode": "severe", "n": 400, "seed": 3})
    trig.trigger.assert_called_once()  # windowed, labelled and dispatched inside one request


def test_simulation_batch_size_is_capped(make_app):
    app, _ = make_app(max_simulate_n=1000)
    with TestClient(app) as c:
        r = c.post("/simulate/batch", json={"mode": "normal", "n": 5000})
    assert r.status_code == 400 and "1000" in r.json()["detail"]


def test_vercel_config_serves_spa_routes():
    import json
    from pathlib import Path

    cfg = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "vercel.json").read_text())
    [rewrite] = cfg["rewrites"]
    assert rewrite["destination"] == "/index.html"  # /app survives a refresh / deep link
    assert cfg["outputDirectory"] == "dist"


def test_severe_simulation_retrains_with_default_label_throttle(make_app):
    """Regression (found on real Lambda): the throttled re-check had just run during the batch,
    and with no further traffic the parked window never retrained."""
    app, trig = make_app(inline_eval_every=200)  # default label_check_seconds=1.0
    with TestClient(app) as c:
        c.post("/simulate/batch", json={"mode": "severe", "n": 400, "seed": 3})
    trig.trigger.assert_called_once()


def test_feedback_unparks_drift_window_immediately(make_app):
    app, trig = make_app(inline_eval_every=200)
    df = oracle.generate_mode(200, "severe", seed=9)
    with TestClient(app) as c:
        rids = [c.post("/predict", json=row_payload(row)).json()["request_id"] for _, row in df.iterrows()]
        trig.trigger.assert_not_called()
        c.post("/feedback", json={"items": [{"request_id": r, "label": int(y)} for r, y in zip(rids, df["label"], strict=True)]})
    trig.trigger.assert_called_once()
