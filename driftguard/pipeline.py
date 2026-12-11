"""Window processing shared by the local Drift Monitor and cloud-mode inline evaluation.

archive window -> evaluate drift vs. active reference -> publish telemetry ->
(on breach) cooldown guard -> distributed lock -> RetrainTriggerAdapter.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from driftguard import keys, metrics, streams
from driftguard.adapters.storage import StorageAdapter
from driftguard.adapters.trigger import RetrainJob, RetrainTriggerAdapter
from driftguard.config import Settings
from driftguard.drift import DriftConfig, evaluate_window
from driftguard.events import EventBus, get_state, set_state
from driftguard.locks import Cooldown, RetrainLock
from driftguard.registry import ModelRegistry
from driftguard.schemas import FEATURE_COLUMNS, ActivePointer, DriftReport, PipelineState

log = logging.getLogger("driftguard.pipeline")

Action = Literal["none", "cooldown", "locked", "triggered", "trigger_failed"]


@dataclass
class WindowOutcome:
    report: DriftReport
    batch_path: str
    action: Action
    job: RetrainJob | None = None


def reference_key_for(version: str | None, storage: StorageAdapter) -> str:
    if version:
        key = f"references/reference_{version}.parquet"
        if storage.exists(key):
            return key
    return "reference.parquet"


def active_pointer_version(redis: Any) -> str | None:
    try:
        raw = redis.get(keys.ACTIVE_VERSION)
        return ActivePointer.model_validate_json(raw).version if raw else None
    except Exception:
        return None


def resolve_live_version(pointer: ActivePointer | None, active, artifact_exists) -> str | None:  # type: ignore[no-untyped-def]
    """Pick the live version: the most recently promoted of the Redis pointer and active_model.json.

    The pointer wins ties and is ignored when its artifact is missing (corrupt / stale).
    """
    candidates = []
    if pointer is not None and artifact_exists(pointer.version):
        candidates.append((pointer.promoted_at, 1, pointer.version))
    if active is not None:
        candidates.append((active.promoted_at, 0, active.active_version))
    return max(candidates)[2] if candidates else None


def records_to_frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for r in records:
        row = {"request_id": r["request_id"], **{c: r["features"][c] for c in FEATURE_COLUMNS}}
        row.update(prediction=r.get("prediction"), model_version=r.get("model_version"), ts=r.get("ts"))
        rows.append(row)
    return pd.DataFrame(rows)


class WindowProcessor:
    def __init__(
        self,
        settings: Settings,
        *,
        redis: Any,
        data_storage: StorageAdapter,
        model_storage: StorageAdapter,
        trigger: RetrainTriggerAdapter | None,
        bus: EventBus | None = None,
    ) -> None:
        self.settings = settings
        self.redis = redis
        self.data = data_storage
        self.registry = ModelRegistry(model_storage)
        self.trigger = trigger
        self.bus = bus or EventBus(redis)
        self.lock = RetrainLock(redis, ttl=settings.lock_ttl_seconds)
        self.cooldown = Cooldown(redis, settings.cooldown_seconds)
        self.config = DriftConfig.from_settings(settings)

    # -- helpers ------------------------------------------------------------
    def load_reference(self) -> pd.DataFrame:
        return self.data.read_parquet(reference_key_for(active_pointer_version(self.redis), self.data))

    def _publish_telemetry(self, report: DriftReport) -> None:
        self.redis.set(keys.DRIFT_LATEST, report.model_dump_json())
        for f, fd in report.features.items():
            k = keys.drift_history_key(f)
            self.redis.lpush(k, json.dumps(
                {"ts": report.ts, "window_id": report.window_id, "value": fd.value, "breached": fd.breached}
            ))
            self.redis.ltrim(k, 0, self.settings.drift_history_len - 1)
        metrics.record_drift(report)
        worst = min(
            (fd for fd in report.features.values() if fd.method == "ks"),
            key=lambda fd: fd.p_value or 1.0, default=None,
        )
        msg = (f"Window {report.window_id}: n={report.n}, evaluated {len(report.features)} features "
               f"in {report.compute_ms:.1f} ms")
        if worst is not None:
            msg += f" (min KS p={worst.p_value:.2g} on {worst.feature})"
        self.bus.publish("STREAM", "window_evaluated", msg, {
            "window_id": report.window_id, "n": report.n, "compute_ms": report.compute_ms,
            "breached_features": report.breached_features,
        })

    # -- main entry point ---------------------------------------------------
    def process(self, records: list[dict[str, Any]]) -> WindowOutcome:
        df = records_to_frame(records)
        labels = streams.fetch_labels(self.redis, df["request_id"].tolist())
        df["label"] = df["request_id"].map(labels).astype(float) if labels else np.nan
        window_id = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        batch_path = f"batches/batch_{window_id}.parquet"
        self.data.write_parquet(batch_path, df)

        report = evaluate_window(self.load_reference(), df, self.config, window_id=window_id)
        self._publish_telemetry(report)

        if not report.any_breach:
            if get_state(self.redis) == PipelineState.DRIFT_DETECTED:
                set_state(self.redis, PipelineState.HEALTHY)
            return WindowOutcome(report, batch_path, "none")

        detail = ", ".join(
            f"{f} ({'p' if report.features[f].method == 'ks' else 'PSI'}="
            f"{report.features[f].value:.2g})" for f in report.breached_features
        )
        self.bus.publish("DRIFT", "drift_detected", f"Drift detected on {detail}", {
            "window_id": window_id,
            "features": {f: report.features[f].value for f in report.breached_features},
        })

        if self.lock.status()["held"]:
            self.bus.publish("DRIFT", "retrain_skipped", "Retraining already in progress — alert logged, skipped",
                             {"reason": "locked", "window_id": window_id})
            return WindowOutcome(report, batch_path, "locked")

        set_state(self.redis, PipelineState.DRIFT_DETECTED)
        if self.cooldown.active():
            remaining = self.cooldown.remaining()
            self.bus.publish("DRIFT", "retrain_skipped", f"Cooldown active ({remaining:.0f}s left) — skipped",
                             {"reason": "cooldown", "remaining": remaining, "window_id": window_id})
            return WindowOutcome(report, batch_path, "cooldown")

        job_id = uuid.uuid4().hex
        if not self.lock.acquire(job_id):
            self.bus.publish("DRIFT", "retrain_skipped", "Lost the race for retraining_lock — skipped",
                             {"reason": "locked", "window_id": window_id})
            return WindowOutcome(report, batch_path, "locked")

        job = RetrainJob(
            job_id=job_id,
            target_version=self.registry.next_version(),
            window_path=batch_path,
            trigger_cause="drift:" + ",".join(report.breached_features),
            drift_summary={f: report.features[f].value for f in report.breached_features},
        )
        try:
            if self.trigger is None:
                raise RuntimeError("no retrain trigger configured")
            info = self.trigger.trigger(job)
        except Exception as exc:
            self.lock.release(job_id)
            set_state(self.redis, PipelineState.HEALTHY)
            self.bus.publish("DOCKER", "trainer_spawn_failed", f"Failed to launch trainer: {exc}",
                             {"job_id": job_id, "error": str(exc)})
            return WindowOutcome(report, batch_path, "trigger_failed", job)

        set_state(self.redis, PipelineState.RETRAINING)
        cid = str(info.get("container_id", ""))[:12]
        where = f"container {cid}" if cid else "remote runner"
        self.bus.publish("DOCKER", "trainer_spawned",
                         f"Spawned trainer for {job.target_version} ({where}, "
                         f"mem={info.get('mem_limit', 'n/a')}, cpus={(info.get('nano_cpus') or 0) / 1e9:g})",
                         {**info, **job.to_dict()})
        return WindowOutcome(report, batch_path, "triggered", job)
