"""Runtime configuration shared by every DriftGuard service.

All values can be overridden with ``DRIFTGUARD_<FIELD_NAME_UPPER>`` environment variables.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, fields
from typing import Any


@dataclass(frozen=True)
class Settings:
    # deployment mode: "local" (docker-compose), "cloud" (Cloud Run) or "lambda" (AWS Lambda)
    mode: str = "local"

    # infrastructure
    redis_url: str = "redis://redis:6379/0"
    api_url: str = "http://serving-api:8000"
    data_dir: str = "/app/data"
    models_dir: str = "/app/models"

    # streams
    stream_maxlen: int = 10_000
    label_ttl_seconds: int = 86_400

    # drift detection
    window_size: int = 200
    ks_pvalue_threshold: float = 0.05
    psi_threshold: float = 0.25
    psi_warning: float = 0.10
    drift_history_len: int = 100

    # retraining safeguards
    lock_ttl_seconds: int = 600
    cooldown_seconds: int = 60

    # champion / challenger gate: promote iff challenger - champion >= gate_margin
    gate_margin: float = 0.03
    baseline_fraction: float = 0.10  # historical baseline gets this share of total training weight
    holdout_fraction: float = 0.2

    # docker-out-of-docker trainer
    trainer_image: str = "driftguard-trainer:latest"
    docker_network: str = "driftguard_net"
    data_volume: str = "driftguard_data_store"
    models_volume: str = "driftguard_model_registry"
    trainer_mem_limit: str = "2g"
    trainer_nano_cpus: int = 2_000_000_000
    trainer_startup_delay: float = 0.0

    # cloud mode
    github_repo: str = ""
    github_token: str = ""
    r2_bucket: str = ""
    r2_endpoint_url: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    cloud_poll_seconds: int = 30
    inline_eval_every: int = 200

    # aws lambda mode
    s3_bucket: str = ""
    pointer_check_seconds: float = 5.0  # throttle for the per-request live-pointer check
    sse_max_seconds: float = 0.0  # >0 ends SSE streams so a frozen/limited invocation can't hang

    # security: when set, /internal/* and /simulate/batch require header X-DriftGuard-Key
    admin_key: str = ""

    # redis command budget (serverless redis bills per command)
    status_cache_seconds: float = 0.0  # cache the redis-backed part of /health/status
    sse_poll_seconds: float = 0.25  # XREAD interval per connected dashboard

    # trainer robustness
    failure_cooldown_seconds: float = 10.0  # backoff after a run that could not train (e.g. no labels)
    label_wait_seconds: float = 5.0  # wait for delayed ground truth before giving up
    min_labels_to_retrain: int = 50  # labelled rows a drifted window needs before a trainer is spawned
    label_grace_seconds: float = 30.0  # how long a drifted window waits for its delayed labels
    label_check_seconds: float = 1.0  # throttle for re-checking parked windows (cloud/lambda inline mode)

    # simulator: largest batch POST /simulate/batch accepts (Lambda image lowers it)
    max_simulate_n: int = 20_000

    # api
    cors_origins: str = "*"

    @classmethod
    def from_env(cls, **overrides: Any) -> Settings:
        values: dict[str, Any] = {}
        for f in fields(cls):
            env_key = f"DRIFTGUARD_{f.name.upper()}"
            if env_key in os.environ:
                raw = os.environ[env_key]
                default = f.default
                if isinstance(default, bool):
                    values[f.name] = raw.lower() in {"1", "true", "yes"}
                elif isinstance(default, int):
                    values[f.name] = int(raw)
                elif isinstance(default, float):
                    values[f.name] = float(raw)
                else:
                    values[f.name] = raw
        values.update(overrides)
        return cls(**values)
