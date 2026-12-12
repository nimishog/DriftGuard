"""Drift Monitor & Orchestrator: windowing, telemetry, safeguards, trainer spawn."""

from unittest.mock import MagicMock

import pytest

from driftguard import keys, oracle, streams
from driftguard.adapters.trigger import RetrainJob, RetrainTriggerAdapter
from driftguard.events import get_state, set_state
from driftguard.locks import Cooldown, RetrainLock
from driftguard.metrics import FEATURE_DRIFT_PVALUE
from driftguard.schemas import (
    FEATURE_COLUMNS,
    ActivePointer,
    DriftReport,
    PipelineState,
)
from services.monitor.worker import DriftMonitor
from tests.helpers import events, row_payload

pytestmark = pytest.mark.unit


@pytest.fixture
def trigger():
    t = MagicMock(spec=RetrainTriggerAdapter)
    t.trigger.return_value = {"container_id": "c0ffee", "mem_limit": "2g", "nano_cpus": 2_000_000_000}
    return t


@pytest.fixture
def monitor(settings, redis, data_storage, model_storage, seeded, trigger):
    return DriftMonitor(
        settings, redis=redis, data_storage=data_storage, model_storage=model_storage, trigger=trigger
    )


def feed(redis, df, prefix="r", labels=False):
    ids = []
    for i, (_, row) in enumerate(df.iterrows()):
        rid = f"{prefix}-{i}"
        ids.append(rid)
        streams.log_prediction(
            redis,
            {"request_id": rid, "features": row_payload(row), "prediction": 0,
             "probability": 0.3, "latency_ms": 1.0, "model_version": "v1", "ts": 1.0},
        )
    if labels:
        streams.log_labels(redis, [{"request_id": r, "label": int(y)} for r, y in zip(ids, df["label"], strict=True)])
    return ids


def test_waits_for_a_full_window(monitor, redis):
    feed(redis, oracle.generate(199, seed=1))
    assert monitor.poll_once(block_ms=None) == []
    feed(redis, oracle.generate(1, seed=2), prefix="late")
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.report.n == 200


def test_processes_every_full_window_and_buffers_remainder(monitor, redis):
    feed(redis, oracle.generate(450, seed=1))
    assert len(monitor.poll_once(block_ms=None)) == 2
    # unprocessed remainder stays pending (crash-safe: not acked until windowed)
    assert redis.xpending(keys.FEATURE_STREAM, keys.MONITOR_GROUP)["pending"] == 50
    feed(redis, oracle.generate(150, seed=2), prefix="more")
    assert len(monitor.poll_once(block_ms=None)) == 1
    assert redis.xpending(keys.FEATURE_STREAM, keys.MONITOR_GROUP)["pending"] == 0


def test_archives_window_with_joined_labels(monitor, redis, data_storage):
    df = oracle.generate(200, seed=3)
    ids = feed(redis, df)
    streams.log_labels(redis, [{"request_id": r, "label": int(y)} for r, y in zip(ids[:100], df.label[:100], strict=False)])
    [outcome] = monitor.poll_once(block_ms=None)
    assert data_storage.list("batches/") == [outcome.batch_path]
    batch = data_storage.read_parquet(outcome.batch_path)
    assert len(batch) == 200
    for col in ["request_id", *FEATURE_COLUMNS, "prediction", "model_version", "ts", "label"]:
        assert col in batch.columns
    assert batch["label"].notna().sum() == 100


def test_publishes_drift_telemetry(monitor, redis):
    feed(redis, oracle.generate(200, seed=4))
    [outcome] = monitor.poll_once(block_ms=None)
    latest = DriftReport.model_validate_json(redis.get(keys.DRIFT_LATEST))
    assert latest.window_id == outcome.report.window_id
    hist = redis.lrange(keys.drift_history_key("amount"), 0, -1)
    assert len(hist) == 1 and '"value"' in hist[0]
    assert events(redis, "window_evaluated", tag="STREAM")
    gauge = FEATURE_DRIFT_PVALUE.labels(feature="amount")._value.get()
    assert gauge == pytest.approx(outcome.report.features["amount"].p_value)


def test_clean_traffic_never_triggers(monitor, redis, trigger):
    feed(redis, oracle.generate(200, seed=5))
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "none"
    trigger.trigger.assert_not_called()
    assert get_state(redis) == PipelineState.HEALTHY


def test_drift_acquires_lock_and_spawns_trainer(monitor, redis, trigger):
    feed(redis, oracle.generate_mode(200, "severe", seed=6), labels=True)
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "triggered"
    trigger.trigger.assert_called_once()
    job: RetrainJob = trigger.trigger.call_args.args[0]
    assert job.target_version == "v2"
    assert job.window_path == outcome.batch_path
    assert job.trigger_cause.startswith("drift")
    assert redis.get(keys.RETRAIN_LOCK) == job.job_id
    assert get_state(redis) == PipelineState.RETRAINING
    assert events(redis, "drift_detected", tag="DRIFT")
    [spawned] = events(redis, "trainer_spawned", tag="DOCKER")
    assert spawned["payload"]["container_id"] == "c0ffee"


def test_drift_during_cooldown_is_skipped(monitor, redis, trigger):
    Cooldown(redis, 60).mark()
    feed(redis, oracle.generate_mode(200, "severe", seed=6))
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "cooldown"
    trigger.trigger.assert_not_called()
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert events(redis, "retrain_skipped", tag="DRIFT")


def test_drift_while_another_trainer_runs_is_skipped(monitor, redis, trigger):
    RetrainLock(redis).acquire("other-job")
    feed(redis, oracle.generate_mode(200, "severe", seed=6))
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "locked"
    trigger.trigger.assert_not_called()
    assert redis.get(keys.RETRAIN_LOCK) == "other-job"


def test_trigger_failure_releases_lock(monitor, redis, trigger):
    trigger.trigger.side_effect = RuntimeError("docker daemon unreachable")
    feed(redis, oracle.generate_mode(200, "severe", seed=6), labels=True)
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "trigger_failed"
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert events(redis, "trainer_spawn_failed", tag="DOCKER")
    assert get_state(redis) == PipelineState.HEALTHY


def test_compares_against_reference_of_active_version(monitor, redis, data_storage, trigger):
    drifted_ref = oracle.generate_mode(1000, "severe", seed=7)[list(FEATURE_COLUMNS)]
    data_storage.write_parquet("references/reference_v2.parquet", drifted_ref)
    redis.set(keys.ACTIVE_VERSION, ActivePointer(version="v2", artifact_path="model_v2.joblib").model_dump_json())
    feed(redis, oracle.generate_mode(200, "severe", seed=8))
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "none"


def test_drift_detected_state_clears_on_clean_window(monitor, redis):
    set_state(redis, PipelineState.DRIFT_DETECTED)
    feed(redis, oracle.generate(200, seed=9))
    monitor.poll_once(block_ms=None)
    assert get_state(redis) == PipelineState.HEALTHY


# -- retraining needs ground truth ----------------------------------------------------
def test_unlabelled_drift_is_parked_without_spending_lock_or_cooldown(monitor, redis, trigger):
    feed(redis, oracle.generate_mode(200, "severe", seed=30))
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "awaiting_labels"
    trigger.trigger.assert_not_called()
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert not Cooldown(redis, 60).active()
    assert events(redis, "retrain_deferred", tag="DRIFT")


def test_parked_window_spawns_trainer_once_labels_arrive(monitor, redis, trigger):
    df = oracle.generate_mode(200, "severe", seed=31)
    ids = feed(redis, df)
    assert monitor.poll_once(block_ms=None)[0].action == "awaiting_labels"
    streams.log_labels(redis, [{"request_id": r, "label": int(y)} for r, y in zip(ids, df["label"], strict=True)])
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "triggered"
    assert trigger.trigger.call_args.args[0].window_path == outcome.batch_path
    assert get_state(redis) == PipelineState.RETRAINING


def test_parked_window_expires_when_labels_never_come(settings, redis, data_storage, model_storage, seeded, trigger):
    s = settings.__class__(**{**settings.__dict__, "label_grace_seconds": 0.2})
    m = DriftMonitor(s, redis=redis, data_storage=data_storage, model_storage=model_storage, trigger=trigger)
    feed(redis, oracle.generate_mode(200, "severe", seed=32))
    m.poll_once(block_ms=None)
    import time
    time.sleep(0.3)
    assert m.poll_once(block_ms=None) == []
    trigger.trigger.assert_not_called()
    [skip] = [e for e in events(redis, "retrain_skipped") if e["payload"]["reason"] == "no_labels"]
    assert skip
    assert get_state(redis) == PipelineState.HEALTHY


def test_unlabelled_false_alarm_never_blocks_a_real_labelled_drift(monitor, redis, trigger):
    """The k6 failure mode: false alarms on unlabelled traffic must not starve a real incident."""
    feed(redis, oracle.generate_mode(200, "severe", seed=33), prefix="noise")  # never gets labels
    monitor.poll_once(block_ms=None)
    df = oracle.generate_mode(200, "severe", seed=34)
    ids = feed(redis, df, prefix="real")
    monitor.poll_once(block_ms=None)
    streams.log_labels(redis, [{"request_id": r, "label": int(y)} for r, y in zip(ids, df["label"], strict=True)])
    [outcome] = monitor.poll_once(block_ms=None)
    assert outcome.action == "triggered"
    trigger.trigger.assert_called_once()


def test_one_incident_spawns_one_trainer(monitor, redis, trigger):
    frames = [oracle.generate_mode(200, "severe", seed=40 + i) for i in range(4)]
    all_ids = [feed(redis, f, prefix=f"burst{i}") for i, f in enumerate(frames)]
    monitor.poll_once(block_ms=None)
    for ids, f in zip(all_ids, frames, strict=True):
        streams.log_labels(redis, [{"request_id": r, "label": int(y)} for r, y in zip(ids, f["label"], strict=True)])
    monitor.poll_once(block_ms=None)
    monitor.poll_once(block_ms=None)
    trigger.trigger.assert_called_once()
    assert [e for e in events(redis, "retrain_skipped") if e["payload"]["reason"] == "covered"]
