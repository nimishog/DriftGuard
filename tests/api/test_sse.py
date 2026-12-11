"""GET /events/stream — Server-Sent Events for the live pipeline log."""

import json

import pytest

from driftguard.events import EventBus

pytestmark = pytest.mark.api


def parse_sse(text):
    msgs, cur = [], {}
    for line in text.splitlines():
        if not line.strip():
            if cur:
                msgs.append(cur)
                cur = {}
            continue
        if line.startswith(":"):
            continue
        k, _, v = line.partition(":")
        cur[k] = v.strip()
    if cur:
        msgs.append(cur)
    return msgs


def test_streams_events_in_order(client, redis):
    bus = EventBus(redis)
    for tag, t in [("DRIFT", "drift_detected"), ("DOCKER", "trainer_spawned"), ("GATE", "challenger_promoted")]:
        bus.publish(tag, t, t)
    r = client.get("/events/stream", params={"last_id": "0", "limit": 3, "timeout": 2})
    assert r.headers["content-type"].startswith("text/event-stream")
    msgs = [m for m in parse_sse(r.text) if m.get("event") == "pipeline"]
    assert [json.loads(m["data"])["type"] for m in msgs] == ["drift_detected", "trainer_spawned", "challenger_promoted"]
    assert all(m.get("id") for m in msgs)


def test_resume_from_last_id(client, redis):
    bus = EventBus(redis)
    for i in range(3):
        bus.publish("STREAM", "window_evaluated", f"w{i}")
    first_id = bus.read("0")[0][0]
    r = client.get("/events/stream", params={"last_id": first_id, "limit": 2, "timeout": 2})
    msgs = [m for m in parse_sse(r.text) if m.get("event") == "pipeline"]
    assert [json.loads(m["data"])["message"] for m in msgs] == ["w1", "w2"]


def test_default_backfills_last_50(client, redis):
    bus = EventBus(redis)
    for i in range(60):
        bus.publish("STREAM", "window_evaluated", f"w{i}")
    r = client.get("/events/stream", params={"limit": 50, "timeout": 2})
    msgs = [m for m in parse_sse(r.text) if m.get("event") == "pipeline"]
    assert json.loads(msgs[0]["data"])["message"] == "w10"
    assert len(msgs) == 50


def test_timeout_ends_idle_stream(client):
    r = client.get("/events/stream", params={"limit": 1, "timeout": 0.5})
    assert r.status_code == 200
