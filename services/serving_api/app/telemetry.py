"""In-process latency tracking and rolling accuracy helpers."""

from __future__ import annotations

from typing import Any


class LatencyTracker:
    def __init__(self, maxlen: int = 5000) -> None:
        raise NotImplementedError

    def record(self, ms: float) -> None:
        raise NotImplementedError

    def percentiles(self) -> dict[str, float | int]:
        """{"p50", "p95", "p99", "count"} in milliseconds (0 when empty)."""
        raise NotImplementedError


def rolling_metrics(pairs: list[tuple[int, int]]) -> dict[str, Any]:
    """(prediction, label) pairs -> {"accuracy", "f1", "n"} (None when empty)."""
    raise NotImplementedError
