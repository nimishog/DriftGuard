"""Test helpers shared across suites."""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from driftguard import keys
from driftguard.schemas import FEATURE_COLUMNS


def payload(**overrides: Any) -> dict[str, Any]:
    base = {
        "amount": 100.0,
        "tenure": 36.0,
        "velocity": 5.0,
        "balance": 2000.0,
        "channel": "web",
        "hour": 12,
    }
    base.update(overrides)
    return base


def row_payload(row: Any) -> dict[str, Any]:
    """Convert an oracle DataFrame row to a /predict payload."""
    out = {c: row[c] for c in FEATURE_COLUMNS}
    out["hour"] = int(out["hour"])
    for c in ("amount", "tenure", "velocity", "balance"):
        out[c] = float(out[c])
    return out


def events(redis: Any, type: str | None = None, tag: str | None = None) -> list[dict[str, Any]]:
    """All pipeline events (chronological), optionally filtered."""
    out = []
    for _id, fields in redis.xrange(keys.PIPELINE_EVENTS):
        ev = json.loads(fields["data"])
        if type and ev["type"] != type:
            continue
        if tag and ev["tag"] != tag:
            continue
        out.append(ev)
    return out


def stream_records(redis: Any, stream: str = keys.FEATURE_STREAM) -> list[dict[str, Any]]:
    return [json.loads(f["data"]) for _id, f in redis.xrange(stream)]


class TaggedModel:
    """Picklable fake model whose identity can be checked after a hot-swap."""

    def __init__(self, tag: str, p: float = 0.6) -> None:
        self.tag = tag
        self.p = p

    def predict_proba(self, X: Any) -> np.ndarray:
        return np.tile([1 - self.p, self.p], (len(X), 1))

    def predict(self, X: Any) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


class BrokenModel:
    """Picklable model that fails warm-up (schema-incompatible)."""

    def predict_proba(self, X: Any) -> np.ndarray:
        raise ValueError("feature mismatch: expected 12 columns")

    def predict(self, X: Any) -> np.ndarray:
        raise ValueError("feature mismatch")
