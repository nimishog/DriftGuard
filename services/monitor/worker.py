"""Drift Monitor & Orchestrator (control plane worker).

Consumes ``feature_stream`` through the ``drift_monitor`` consumer group, slices it into
fixed-size windows and hands each to the shared WindowProcessor (drift math, telemetry,
cooldown + lock safeguards, Docker-out-of-Docker trainer spawn). Entries are only XACKed
once their window has been processed, so a crash replays the partial window on restart.
"""

from __future__ import annotations

import logging
import signal
import socket
import time
from typing import Any

from driftguard import streams
from driftguard.adapters.storage import StorageAdapter, build_storages
from driftguard.adapters.trigger import RetrainTriggerAdapter, build_trigger
from driftguard.config import Settings
from driftguard.events import EventBus
from driftguard.pipeline import WindowOutcome, WindowProcessor

log = logging.getLogger("driftguard.monitor")

__all__ = ["DriftMonitor", "WindowOutcome", "main"]


class DriftMonitor:
    def __init__(
        self,
        settings: Settings,
        *,
        redis: Any,
        data_storage: StorageAdapter,
        model_storage: StorageAdapter,
        trigger: RetrainTriggerAdapter,
        consumer: str = "monitor-1",
    ) -> None:
        self.settings = settings
        self.redis = redis
        self.consumer = consumer
        self.processor = WindowProcessor(
            settings, redis=redis, data_storage=data_storage, model_storage=model_storage,
            trigger=trigger, bus=EventBus(redis),
        )
        self._buffer: list[tuple[str, dict[str, Any]]] = []
        self._recovered = False
        self._running = True
        streams.ensure_group(redis)

    def _read(self, block_ms: int | None) -> list[tuple[str, dict[str, Any]]]:
        count = max(self.settings.window_size * 5, 1000)
        if not self._recovered:  # replay entries delivered to us before a crash but never acked
            self._recovered = True
            pending = streams.read_group(self.redis, self.consumer, count=count, block_ms=None, pending=True)
            if pending:
                log.info("recovered %d pending stream entries", len(pending))
                return pending
        return streams.read_group(self.redis, self.consumer, count=count, block_ms=block_ms)

    def poll_once(self, block_ms: int | None = 1000) -> list[WindowOutcome]:
        """Consume available stream entries; process every full window."""
        self._buffer.extend(self._read(block_ms))
        outcomes: list[WindowOutcome] = self.processor.check_pending()
        n = self.settings.window_size
        while len(self._buffer) >= n:
            window, self._buffer = self._buffer[:n], self._buffer[n:]
            outcome = self.process_window([rec for _, rec in window])
            streams.ack(self.redis, [entry_id for entry_id, _ in window])
            outcomes.append(outcome)
            log.info("window %s: breach=%s action=%s", outcome.report.window_id,
                     outcome.report.breached_features or "-", outcome.action)
        return outcomes

    def process_window(self, records: list[dict[str, Any]]) -> WindowOutcome:
        return self.processor.process(records)

    def load_reference(self) -> Any:
        """Reference for the active version (references/reference_{v}.parquet), else reference.parquet."""
        return self.processor.load_reference()

    def stop(self, *_: Any) -> None:
        self._running = False

    def run_forever(self) -> None:
        log.info("drift monitor %s consuming feature_stream (window=%d)", self.consumer, self.settings.window_size)
        while self._running:
            try:
                self.poll_once(block_ms=500)  # short block: parked windows are re-checked each loop
            except Exception as exc:
                log.warning("monitor loop error (retrying in 2s): %s", exc)
                time.sleep(2)


def main() -> int:
    import redis as redis_lib
    from prometheus_client import start_http_server

    from driftguard.metrics import REGISTRY

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    redis = redis_lib.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=10)
    while True:  # wait for redis on cold start
        try:
            redis.ping()
            break
        except redis_lib.exceptions.ConnectionError:
            log.info("waiting for redis...")
            time.sleep(1)
    data, models = build_storages(settings)
    start_http_server(9100, registry=REGISTRY)
    monitor = DriftMonitor(settings, redis=redis, data_storage=data, model_storage=models,
                           trigger=build_trigger(settings), consumer=socket.gethostname())
    signal.signal(signal.SIGTERM, monitor.stop)
    signal.signal(signal.SIGINT, monitor.stop)
    monitor.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
