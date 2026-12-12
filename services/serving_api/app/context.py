"""Per-app dependency container and shared swap logic."""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from driftguard import keys, metrics
from driftguard.adapters.storage import StorageAdapter
from driftguard.config import Settings
from driftguard.events import EventBus, set_state
from driftguard.registry import ModelRegistry, artifact_key, version_number
from driftguard.schemas import ActivePointer, PipelineState
from services.serving_api.app.hotswap import HotSwapManager, SwapResult
from services.serving_api.app.telemetry import LatencyTracker

log = logging.getLogger("driftguard.api")

WARMUP_ROWS: list[dict[str, Any]] = [
    {"amount": 100.0, "tenure": 36.0, "velocity": 5.0, "balance": 2000.0, "channel": "web", "hour": 12},
    {"amount": 180.0, "tenure": 6.0, "velocity": 9.0, "balance": 400.0, "channel": "atm", "hour": 3},
]


@dataclass
class AppContext:
    settings: Settings
    redis: Any
    data_storage: StorageAdapter | None
    model_storage: StorageAdapter
    trigger: Any = None
    registry: ModelRegistry = field(init=False)
    hotswap: HotSwapManager = field(init=False)
    bus: EventBus = field(init=False)
    latency: LatencyTracker = field(default_factory=LatencyTracker)
    reload_lock: threading.Lock = field(default_factory=threading.Lock)
    inline: Any = None
    sync_telemetry: bool = False  # lambda: write telemetry before responding
    pointer_sync: Any = None  # lambda: callable checked (throttled) on each request
    _last_pointer_check: float = field(default=float("-inf"), init=False)

    def maybe_sync_pointer(self) -> None:
        """Adopt a moved live pointer at most once every ``pointer_check_seconds``; never raises."""
        if self.pointer_sync is None:
            return
        now = time.monotonic()
        if now - self._last_pointer_check < self.settings.pointer_check_seconds:
            return
        self._last_pointer_check = now
        try:
            self.pointer_sync()
        except Exception as exc:
            log.warning("pointer check skipped: %s", exc)

    def __post_init__(self) -> None:
        self.registry = ModelRegistry(self.model_storage)
        self.hotswap = HotSwapManager(self.registry, WARMUP_ROWS)
        self.bus = EventBus(self.redis)

    # -- pointer resolution -------------------------------------------------
    def read_pointer(self) -> ActivePointer | None:
        try:
            raw = self.redis.get(keys.ACTIVE_VERSION)
            return ActivePointer.model_validate_json(raw) if raw else None
        except Exception as exc:
            log.warning("could not read live pointer from redis: %s", exc)
            return None

    def resolve_active_version(self) -> str | None:
        """Newest of (Redis live pointer with existing artifact, active_model.json)."""
        from driftguard.pipeline import resolve_live_version

        return resolve_live_version(self.read_pointer(), self.registry.get_active(), self.registry.artifact_exists)

    # -- swapping -------------------------------------------------------------
    def swap_to(self, version: str, source: str) -> SwapResult:
        with self.reload_lock:
            set_state(self.redis, PipelineState.HOT_SWAPPING)
            try:
                result = self.hotswap.reload(version)
            finally:
                set_state(self.redis, PipelineState.HEALTHY)
            metrics.MODEL_SWAP_DURATION.set(result.duration_s)
            with contextlib.suppress(ValueError):
                metrics.ACTIVE_MODEL_VERSION.set(version_number(version))
            try:
                ptr = self.read_pointer()
                if source == "rollback" or ptr is None or ptr.version != version:
                    self.redis.set(keys.ACTIVE_VERSION, ActivePointer(
                        version=version, artifact_path=artifact_key(version), source=source,  # type: ignore[arg-type]
                    ).model_dump_json())
            except Exception as exc:
                log.warning("could not update live pointer: %s", exc)
            return result
