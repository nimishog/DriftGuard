"""Zero-downtime model hot-swapping."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from driftguard.registry import ModelRegistry


class IncompatibleModelError(RuntimeError):
    """The candidate model failed its warm-up prediction."""


@dataclass
class SwapResult:
    version: str
    previous_version: str | None
    duration_s: float


class HotSwapManager:
    """Holds the live model reference.

    ``reload`` deserializes + warms up the candidate *outside* the lock, then takes the
    RLock only for the reference swap, so in-flight requests finish on the old object.
    """

    def __init__(self, registry: ModelRegistry, warmup_rows: list[dict[str, Any]]) -> None:
        self.registry = registry
        self.warmup_rows = warmup_rows
        self.lock = threading.RLock()
        self._model: Any = None
        self._version: str | None = None

    def snapshot(self) -> tuple[Any, str | None]:
        raise NotImplementedError

    @property
    def version(self) -> str | None:
        return self._version

    def reload(self, version: str) -> SwapResult:
        """Raises ModelNotFoundError / IncompatibleModelError; old model keeps serving."""
        raise NotImplementedError
