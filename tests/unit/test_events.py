"""Pipeline event bus + pipeline state."""

import json
import time
from unittest.mock import MagicMock

import pytest
import redis as redis_lib

from driftguard import keys
from driftguard.events import EventBus, get_state, set_state
from driftguard.schemas import Event, PipelineState

pytestmark = pytest.mark.unit


def test_publish_appends_to_stream(redis):
    ev = EventBus(redis).publish("DRIFT", "drift_detected", "KS breach on amount", {"feature": "amount"})
    assert isinstance(ev, Event)
    [(_id, fields)] = redis.xrange(keys.PIPELINE_EVENTS)
    stored = Event.model_validate_json(fields["data"])
    assert (stored.tag, stored.type, stored.payload) == ("DRIFT", "drift_detected", {"feature": "amount"})


def test_publish_fans_out_over_pubsub(redis):
    p = redis.pubsub()
    p.subscribe(keys.PIPELINE_PUBSUB)
    p.get_message(timeout=1)  # subscribe confirmation
    EventBus(redis).publish("SERVE", "model_reloaded", "v2 live")
    msg = None
    deadline = time.time() + 2
    while msg is None and time.time() < deadline:
        msg = p.get_message(timeout=0.2)
    assert msg and json.loads(msg["data"])["type"] == "model_reloaded"


def test_invalid_tag_rejected(redis):
    with pytest.raises(ValueError):
        EventBus(redis).publish("NOPE", "x", "y")


def test_read_after_id_in_order(redis):
    bus = EventBus(redis)
    for i in range(3):
        bus.publish("STREAM", "window_evaluated", f"w{i}")
    items = bus.read("0")
    assert [e.message for _, e in items] == ["w0", "w1", "w2"]
    rest = bus.read(items[0][0])
    assert [e.message for _, e in rest] == ["w1", "w2"]


def test_recent_returns_last_n_chronologically(redis):
    bus = EventBus(redis)
    for i in range(5):
        bus.publish("STREAM", "window_evaluated", f"w{i}")
    assert [e.message for e in bus.recent(2)] == ["w3", "w4"]


def test_publish_never_raises_when_redis_down():
    broken = MagicMock()
    broken.xadd.side_effect = redis_lib.exceptions.ConnectionError("down")
    broken.publish.side_effect = redis_lib.exceptions.ConnectionError("down")
    ev = EventBus(broken).publish("GATE", "challenger_rejected", "rejected")
    assert ev.type == "challenger_rejected"


def test_pipeline_state_roundtrip(redis):
    assert get_state(redis) == PipelineState.HEALTHY
    set_state(redis, PipelineState.RETRAINING)
    assert get_state(redis) == PipelineState.RETRAINING
    assert redis.get(keys.PIPELINE_STATE) == "Retraining"
