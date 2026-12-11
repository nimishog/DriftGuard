"""Feature / label stream helpers (Redis Streams + consumer groups)."""

from __future__ import annotations

from typing import Any

from driftguard import keys


def log_prediction(redis: Any, record: dict[str, Any], *, maxlen: int = 10_000) -> str:
    """XADD the prediction record to feature_stream (MAXLEN ~) and cache the prediction."""
    raise NotImplementedError


def log_labels(redis: Any, items: list[dict[str, Any]], *, ttl: int = 86_400) -> int:
    """XADD labels to label_stream and SET per-request label keys. Returns count."""
    raise NotImplementedError


def fetch_labels(redis: Any, request_ids: list[str]) -> dict[str, int]:
    raise NotImplementedError


def fetch_predictions(redis: Any, request_ids: list[str]) -> dict[str, int]:
    raise NotImplementedError


def ensure_group(redis: Any, stream: str = keys.FEATURE_STREAM, group: str = keys.MONITOR_GROUP) -> None:
    raise NotImplementedError


def read_group(
    redis: Any,
    consumer: str,
    *,
    count: int = 200,
    block_ms: int | None = 1000,
    stream: str = keys.FEATURE_STREAM,
    group: str = keys.MONITOR_GROUP,
) -> list[tuple[str, dict[str, Any]]]:
    raise NotImplementedError


def ack(redis: Any, ids: list[str], *, stream: str = keys.FEATURE_STREAM, group: str = keys.MONITOR_GROUP) -> int:
    raise NotImplementedError
