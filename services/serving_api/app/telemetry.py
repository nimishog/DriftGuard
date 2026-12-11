"""In-process latency tracking and rolling accuracy helpers."""

from __future__ import annotations

import threading
from collections import deque
from typing import Any

import numpy as np


class LatencyTracker:
    def __init__(self, maxlen: int = 5000) -> None:
        self._buf: deque[float] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def record(self, ms: float) -> None:
        with self._lock:
            self._buf.append(ms)

    def percentiles(self) -> dict[str, float | int]:
        """{"p50", "p95", "p99", "count"} in milliseconds (0 when empty)."""
        with self._lock:
            data = np.fromiter(self._buf, dtype=float)
        if data.size == 0:
            return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "count": 0}
        p50, p95, p99 = np.percentile(data, [50, 95, 99])
        return {"p50": round(float(p50), 3), "p95": round(float(p95), 3),
                "p99": round(float(p99), 3), "count": int(data.size)}


def rolling_metrics(pairs: list[tuple[int, int]]) -> dict[str, Any]:
    """(prediction, label) pairs -> {"accuracy", "f1", "n"} (None when empty)."""
    if not pairs:
        return {"accuracy": None, "f1": None, "n": 0}
    pred = np.array([p for p, _ in pairs])
    y = np.array([lbl for _, lbl in pairs])
    tp = int(np.sum((pred == 1) & (y == 1)))
    fp = int(np.sum((pred == 1) & (y == 0)))
    fn = int(np.sum((pred == 0) & (y == 1)))
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
    return {"accuracy": round(float(np.mean(pred == y)), 4), "f1": round(f1, 4), "n": len(pairs)}
