"""Feature / label stream helpers (Redis Streams + consumer groups)."""

from __future__ import annotations

import json
import time
from typing import Any

import redis as redis_lib

from driftguard import keys


def log_prediction(redis: Any, record: dict[str, Any], *, maxlen: int = 10_000, ttl: int = 86_400) -> str:
    """XADD the prediction record to feature_stream (MAXLEN ~) and cache the prediction."""
    entry_id = redis.xadd(
        keys.FEATURE_STREAM, {"data": json.dumps(record)}, maxlen=maxlen, approximate=True
    )
    redis.set(keys.pred_key(record["request_id"]), int(record["prediction"]), ex=ttl)
    return entry_id


def log_predictions(redis: Any, records: list[dict[str, Any]], *, maxlen: int = 10_000, ttl: int = 86_400) -> int:
    """Batch form of log_prediction: one pipelined round trip for the whole batch.

    Serverless Redis sits ~10-30 ms away; 400 predictions x 2 sequential commands would
    take seconds, the pipeline takes one round trip.
    """
    if not records:
        return 0
    pipe = redis.pipeline(transaction=False)
    for record in records:
        pipe.xadd(keys.FEATURE_STREAM, {"data": json.dumps(record)}, maxlen=maxlen, approximate=True)
        pipe.set(keys.pred_key(record["request_id"]), int(record["prediction"]), ex=ttl)
    pipe.execute()
    return len(records)


def log_labels(redis: Any, items: list[dict[str, Any]], *, ttl: int = 86_400, maxlen: int = 10_000) -> int:
    """XADD labels to label_stream and SET per-request label keys (one pipelined round trip)."""
    if not items:
        return 0
    now = time.time()
    pipe = redis.pipeline(transaction=False)
    for it in items:
        rid, lbl = str(it["request_id"]), int(it["label"])
        pipe.xadd(
            keys.LABEL_STREAM, {"data": json.dumps({"request_id": rid, "label": lbl, "ts": now})},
            maxlen=maxlen, approximate=True,
        )
        pipe.set(keys.label_key(rid), lbl, ex=ttl)
    pipe.execute()
    return len(items)


def _mget_ints(redis: Any, request_ids: list[str], keyfn) -> dict[str, int]:  # type: ignore[no-untyped-def]
    if not request_ids:
        return {}
    out: dict[str, int] = {}
    for i in range(0, len(request_ids), 500):
        chunk = request_ids[i:i + 500]
        for rid, v in zip(chunk, redis.mget([keyfn(r) for r in chunk]), strict=True):
            if v is not None:
                out[rid] = int(v)
    return out


def fetch_labels(redis: Any, request_ids: list[str]) -> dict[str, int]:
    return _mget_ints(redis, request_ids, keys.label_key)


def fetch_predictions(redis: Any, request_ids: list[str]) -> dict[str, int]:
    return _mget_ints(redis, request_ids, keys.pred_key)


def ensure_group(redis: Any, stream: str = keys.FEATURE_STREAM, group: str = keys.MONITOR_GROUP) -> None:
    try:
        redis.xgroup_create(stream, group, id="0", mkstream=True)
    except redis_lib.exceptions.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def read_group(
    redis: Any,
    consumer: str,
    *,
    count: int = 200,
    block_ms: int | None = 1000,
    stream: str = keys.FEATURE_STREAM,
    group: str = keys.MONITOR_GROUP,
    pending: bool = False,
) -> list[tuple[str, dict[str, Any]]]:
    """Read new entries (``>``) or, with ``pending=True``, this consumer's un-acked backlog."""
    resp = redis.xreadgroup(group, consumer, {stream: "0" if pending else ">"}, count=count, block=block_ms)
    out = []
    for _s, entries in resp or []:
        for entry_id, fields in entries:
            if fields and "data" in fields:
                out.append((entry_id, json.loads(fields["data"])))
    return out


def ack(redis: Any, ids: list[str], *, stream: str = keys.FEATURE_STREAM, group: str = keys.MONITOR_GROUP) -> int:
    return int(redis.xack(stream, group, *ids)) if ids else 0
