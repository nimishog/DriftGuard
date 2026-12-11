"""Cloud (scale-to-zero) mode helpers: inline drift evaluation + live-pointer polling."""

from __future__ import annotations

import logging
import threading
from typing import Any

from driftguard.pipeline import WindowProcessor

log = logging.getLogger("driftguard.cloud")


class InlineDriftEvaluator:
    """Replaces the persistent monitor worker: evaluate every N predictions in-process."""

    def __init__(self, processor: WindowProcessor, every: int) -> None:
        self.processor = processor
        self.every = every
        self._buf: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def add(self, record: dict[str, Any]) -> None:
        with self._lock:
            self._buf.append(record)
            if len(self._buf) < self.every:
                return
            window, self._buf = self._buf[: self.every], self._buf[self.every:]
        self.processor.process(window)


class PointerPoller:
    """Every ``interval`` s, hot-swap if the Redis live pointer moved (no reload webhook)."""

    def __init__(self, sync, interval: float) -> None:  # type: ignore[no-untyped-def]
        self.sync = sync
        self.interval = interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="pointer-poller", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.sync()
            except Exception as exc:
                log.warning("pointer sync failed: %s", exc)
