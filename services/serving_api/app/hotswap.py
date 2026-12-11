"""Zero-downtime model hot-swapping."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

from driftguard.modeling import compile_scorer, to_frame
from driftguard.registry import ModelRegistry


class IncompatibleModelError(RuntimeError):
    """The candidate model failed its warm-up prediction."""


@dataclass
class SwapResult:
    version: str
    previous_version: str | None
    duration_s: float


@dataclass(frozen=True)
class Served:
    model: Any
    version: str | None
    scorer: Any


_EMPTY = Served(None, None, None)


class HotSwapManager:
    """Holds the live model reference.

    ``reload`` deserializes + warms up the candidate *outside* the lock, then takes the
    RLock only for the reference swap, so in-flight requests finish on the old object.
    Model, version and compiled scorer live in one immutable object, so a reader can
    never observe a model paired with the wrong version.
    """

    def __init__(self, registry: ModelRegistry, warmup_rows: list[dict[str, Any]]) -> None:
        self.registry = registry
        self.warmup_rows = warmup_rows
        self.lock = threading.RLock()
        self._served: Served = _EMPTY

    def snapshot(self) -> tuple[Any, str | None]:
        s = self._served  # single attribute read: atomic under the GIL
        return s.model, s.version

    def served(self) -> Served:
        return self._served

    @property
    def version(self) -> str | None:
        return self._served.version

    def _warm_up(self, model: Any, scorer: Any) -> None:
        try:
            proba = model.predict_proba(to_frame(self.warmup_rows))
            if getattr(proba, "shape", (0, 0))[1] != 2:
                raise ValueError(f"expected binary probabilities, got shape {proba.shape}")
            for row in self.warmup_rows:
                p = scorer(row)
                if not 0.0 <= p <= 1.0:
                    raise ValueError(f"scorer returned {p}")
        except Exception as exc:
            raise IncompatibleModelError(f"warm-up prediction failed: {exc}") from exc

    def reload(self, version: str) -> SwapResult:
        """Raises ModelNotFoundError / IncompatibleModelError; old model keeps serving."""
        t0 = time.perf_counter()
        model = self.registry.load_model(version)  # disk I/O + unpickle: no lock held
        scorer = compile_scorer(model)
        self._warm_up(model, scorer)  # schema validation: no lock held
        candidate = Served(model, version, scorer)
        with self.lock:  # microseconds: just the reference swap
            previous = self._served.version
            self._served = candidate
        return SwapResult(version, previous, time.perf_counter() - t0)
