"""Feature/label stream helpers and consumer groups."""

from unittest.mock import MagicMock

import pytest

from driftguard import keys, streams
from tests.helpers import stream_records

pytestmark = pytest.mark.unit

RECORD = {
    "request_id": "r1",
    "features": {"amount": 1.0},
    "prediction": 1,
    "probability": 0.7,
    "latency_ms": 1.2,
    "model_version": "v1",
    "ts": 1.0,
}


def test_log_prediction_appends_json_and_caches_prediction(redis):
    streams.log_prediction(redis, RECORD)
    assert stream_records(redis) == [RECORD]
    assert streams.fetch_predictions(redis, ["r1", "zz"]) == {"r1": 1}


def test_log_prediction_uses_approximate_maxlen():
    r = MagicMock()
    streams.log_prediction(r, RECORD, maxlen=10_000)
    _, kwargs = r.xadd.call_args
    assert kwargs["maxlen"] == 10_000 and kwargs["approximate"] is True


def test_log_and_fetch_labels(redis):
    n = streams.log_labels(redis, [{"request_id": "a", "label": 1}, {"request_id": "b", "label": 0}])
    assert n == 2
    assert redis.xlen(keys.LABEL_STREAM) == 2
    assert streams.fetch_labels(redis, ["a", "b", "c"]) == {"a": 1, "b": 0}
    assert 0 < redis.ttl(keys.label_key("a")) <= 86_400


def test_consumer_group_read_and_ack(redis):
    streams.ensure_group(redis)
    streams.ensure_group(redis)  # idempotent
    for i in range(3):
        streams.log_prediction(redis, {**RECORD, "request_id": f"r{i}"})
    got = streams.read_group(redis, "c1", count=10, block_ms=None)
    assert [rec["request_id"] for _, rec in got] == ["r0", "r1", "r2"]
    assert redis.xpending(keys.FEATURE_STREAM, keys.MONITOR_GROUP)["pending"] == 3
    assert streams.ack(redis, [i for i, _ in got]) == 3
    assert redis.xpending(keys.FEATURE_STREAM, keys.MONITOR_GROUP)["pending"] == 0
    assert streams.read_group(redis, "c1", count=10, block_ms=None) == []
