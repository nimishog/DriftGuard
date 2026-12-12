"""Ephemeral Trainer: train a Challenger, gate it, promote atomically or reject.

Runs as a short-lived sibling container (local) or a GitHub Actions job (cloud):

1. reconcile active_model.json with the Redis live pointer (API rollbacks)
2. join delayed ground-truth labels onto the drifted window
3. train a Challenger on recent labelled traffic (+ historical baseline capped at 10% of weight)
4. score Champion and Challenger on the same holdout drawn from the drifted window
5. gate -> promote (atomic artifact write, pointer flip, baseline refresh, reload webhook)
         or reject (history entry only)
6. always: mark cooldown, release the retraining lock (compare-and-delete)
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import asdict, dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from driftguard import keys, streams
from driftguard.adapters.storage import StorageAdapter, build_storages
from driftguard.adapters.trigger import RetrainJob
from driftguard.config import Settings
from driftguard.events import EventBus, set_state
from driftguard.locks import Cooldown, RetrainLock
from driftguard.modeling import score_model, train_model
from driftguard.pipeline import resolve_live_version
from driftguard.registry import ModelRegistry, artifact_key
from driftguard.schemas import FEATURE_COLUMNS, LABEL_COLUMN, ActivePointer, PipelineState
from services.trainer.gate import evaluate_gate

log = logging.getLogger("driftguard.trainer")
MIN_LABELLED = 50


@dataclass
class TrainResult:
    job_id: str
    version: str
    status: Literal["promoted", "rejected", "failed"]
    champion_score: float | None
    challenger_score: float | None
    reason: str = ""


class TrainingError(RuntimeError):
    pass


def _read_pointer(redis: Any) -> ActivePointer | None:
    try:
        raw = redis.get(keys.ACTIVE_VERSION)
        return ActivePointer.model_validate_json(raw) if raw else None
    except Exception:
        return None


def _labelled_window(window: pd.DataFrame, redis: Any) -> pd.DataFrame:
    df = window.copy()
    if LABEL_COLUMN not in df.columns:
        df[LABEL_COLUMN] = np.nan
    missing = df[LABEL_COLUMN].isna()
    if missing.any() and "request_id" in df.columns:
        late = streams.fetch_labels(redis, df.loc[missing, "request_id"].astype(str).tolist())
        df.loc[missing, LABEL_COLUMN] = df.loc[missing, "request_id"].map(late)
    df = df[df[LABEL_COLUMN].notna()].copy()
    df[LABEL_COLUMN] = df[LABEL_COLUMN].astype(int)
    return df


def _resolve_version(registry: ModelRegistry, requested: str) -> str:
    taken = {h.version for h in registry.history()}
    if requested in taken or registry.artifact_exists(requested):
        return registry.next_version()
    return requested


def run(
    job: RetrainJob,
    *,
    settings: Settings,
    redis: Any,
    data_storage: StorageAdapter,
    model_storage: StorageAdapter,
    http: Any = None,
) -> TrainResult:
    """Full trainer lifecycle; always releases the retraining lock."""
    bus = EventBus(redis)
    registry = ModelRegistry(model_storage)
    lock = RetrainLock(redis, ttl=settings.lock_ttl_seconds)
    version = job.target_version
    champion_f1: float | None = None
    challenger_f1: float | None = None
    t0 = time.perf_counter()
    trained = False  # whether the run got as far as a gate decision
    try:
        if settings.trainer_startup_delay:
            time.sleep(settings.trainer_startup_delay)
        bus.publish("DOCKER", "training_started",
                    f"Trainer {job.job_id[:8]} up — training Challenger for {job.target_version}",
                    {"job_id": job.job_id, "window_path": job.window_path})

        # 1. reconcile registry with the live pointer (rollbacks happen via Redis only)
        active = registry.get_active()
        live = resolve_live_version(_read_pointer(redis), active, registry.artifact_exists)
        if live and (active is None or active.active_version != live):
            log.info("reconciling active_model.json %s -> %s", active and active.active_version, live)
            registry.set_active(live)
        version = _resolve_version(registry, job.target_version)

        # 2. labelled drifted window (delayed ground truth)
        raw_window = data_storage.read_parquet(job.window_path)
        window = _labelled_window(raw_window, redis)
        deadline = time.monotonic() + settings.label_wait_seconds
        while len(window) < MIN_LABELLED and time.monotonic() < deadline:
            time.sleep(0.25)  # delayed ground truth may still be arriving
            window = _labelled_window(raw_window, redis)
        if len(window) < MIN_LABELLED:
            raise TrainingError(f"only {len(window)} labelled rows in window (need {MIN_LABELLED})")
        y = window[LABEL_COLUMN]
        stratify = y if y.value_counts().min() >= 2 else None
        win_train, holdout = train_test_split(
            window, test_size=settings.holdout_fraction, random_state=0, stratify=stratify
        )

        # 3. challenger: recent window + down-weighted historical baseline
        parts, weights = [win_train[[*FEATURE_COLUMNS, LABEL_COLUMN]]], [np.ones(len(win_train))]
        if data_storage.exists("baseline_train.parquet") and settings.baseline_fraction > 0:
            # history regularises but must not out-vote the new regime: cap its total weight
            base = data_storage.read_parquet("baseline_train.parquet")[[*FEATURE_COLUMNS, LABEL_COLUMN]]
            if len(base):
                parts.append(base)
                weights.append(np.full(len(base), settings.baseline_fraction * len(win_train) / len(base)))
        train_df = pd.concat(parts, ignore_index=True)
        challenger = train_model(train_df, sample_weight=np.concatenate(weights))

        # 4. champion vs challenger on the same holdout
        ch = score_model(challenger, holdout)
        challenger_f1 = ch["f1"]
        champ: dict[str, float] | None = None
        if live:
            champ = score_model(registry.load_model(live), holdout)
            champion_f1 = champ["f1"]
        decision = evaluate_gate(champion_f1, challenger_f1, settings.gate_margin)
        run_metrics = {
            "challenger": ch, "champion": champ, "champion_version": live,
            "holdout_n": len(holdout), "train_n": len(train_df), "window_labelled": len(window),
            "train_seconds": round(time.perf_counter() - t0, 3), "reason": decision.reason,
        }

        trained = True
        if not decision.passed:
            registry.reject(version, challenger_score=challenger_f1, champion_score=champion_f1,
                            trigger_cause=job.trigger_cause, metrics=run_metrics)
            set_state(redis, PipelineState.HEALTHY)
            bus.publish("GATE", "challenger_rejected", f"Challenger {version} rejected — {decision.reason}",
                        {"version": version, "champion_version": live, **_scores(champion_f1, challenger_f1)})
            return TrainResult(job.job_id, version, "rejected", champion_f1, challenger_f1, decision.reason)

        # 5. promote: atomic artifact + registry commit, pointer flip, baseline refresh
        registry.promote(version, challenger, validation_score=challenger_f1, trigger_cause=job.trigger_cause,
                         champion_score=champion_f1, metrics=run_metrics)
        reference = window[list(FEATURE_COLUMNS)].reset_index(drop=True)
        data_storage.write_parquet(f"references/reference_{version}.parquet", reference)
        data_storage.write_parquet("reference.parquet", reference)
        data_storage.write_parquet("baseline_train.parquet", window[[*FEATURE_COLUMNS, LABEL_COLUMN]])
        redis.set(keys.ACTIVE_VERSION, ActivePointer(
            version=version, artifact_path=artifact_key(version), source="promotion").model_dump_json())
        set_state(redis, PipelineState.HOT_SWAPPING)
        bus.publish("GATE", "challenger_promoted", f"Challenger {version} promoted — {decision.reason}",
                    {"version": version, "champion_version": live, **_scores(champion_f1, challenger_f1)})
        _notify_reload(settings, http, version, bus, redis)
        return TrainResult(job.job_id, version, "promoted", champion_f1, challenger_f1, decision.reason)

    except Exception as exc:
        log.exception("training job %s failed", job.job_id)
        set_state(redis, PipelineState.HEALTHY)
        bus.publish("GATE", "training_failed", f"Training failed: {exc}", {"job_id": job.job_id, "error": str(exc)})
        return TrainResult(job.job_id, version, "failed", champion_f1, challenger_f1, str(exc))
    finally:
        try:
            cooldown = Cooldown(redis, settings.cooldown_seconds)
            if trained:
                cooldown.mark()
            else:  # could not train (e.g. no labels yet): short backoff, keep the retrain budget
                cooldown.mark(time.time() - max(0.0, settings.cooldown_seconds - settings.failure_cooldown_seconds))
            lock.release(job.job_id)
        except Exception as exc:  # TTL will free the lock if Redis is unreachable
            log.error("could not release lock / mark cooldown: %s", exc)


def _scores(champion: float | None, challenger: float | None) -> dict[str, float | None]:
    return {"champion_f1": champion, "challenger_f1": challenger}


def _notify_reload(settings: Settings, http: Any, version: str, bus: EventBus, redis: Any) -> None:
    if http is None:
        import httpx

        http = httpx.Client(timeout=15)
    try:
        headers = {"X-DriftGuard-Key": settings.admin_key} if settings.admin_key else {}
        r = http.post(f"{settings.api_url}/internal/reload", json={"version": version}, headers=headers)
        if r.status_code >= 300:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    except Exception as exc:
        # The pointer is already flipped: the API adopts it on restart / next poll.
        set_state(redis, PipelineState.HEALTHY)
        bus.publish("SERVE", "reload_failed", f"Reload webhook failed ({exc}); pointer will be adopted on restart",
                    {"version": version})


def main() -> int:
    import redis as redis_lib

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    job = RetrainJob(
        job_id=os.environ["JOB_ID"],
        target_version=os.environ["TARGET_VERSION"],
        window_path=os.environ["WINDOW_PATH"],
        trigger_cause=os.environ.get("TRIGGER_CAUSE", "drift"),
    )
    redis = redis_lib.Redis.from_url(settings.redis_url, decode_responses=True)
    data, models = build_storages(settings)
    result = run(job, settings=settings, redis=redis, data_storage=data, model_storage=models)
    log.info("result: %s", asdict(result))
    return 0 if result.status in ("promoted", "rejected") else 1


if __name__ == "__main__":
    raise SystemExit(main())
