"""Pipeline event bus (Redis Stream ``pipeline_events`` + Pub/Sub) and pipeline state."""

from __future__ import annotations

import logging
from typing import Any

from driftguard import keys
from driftguard.schemas import Event, PipelineState

log = logging.getLogger("driftguard.events")


class EventBus:
    def __init__(self, redis: Any, maxlen: int = 5000) -> None:
        self.redis = redis
        self.maxlen = maxlen

    def publish(self, tag: str, type: str, message: str, payload: dict | None = None) -> Event:
        """XADD to pipeline_events and PUBLISH; never raises on Redis failure."""
        ev = Event(tag=tag, type=type, message=message, payload=payload or {})  # type: ignore[arg-type]
        data = ev.model_dump_json()
        try:
            self.redis.xadd(keys.PIPELINE_EVENTS, {"data": data}, maxlen=self.maxlen, approximate=True)
            self.redis.publish(keys.PIPELINE_PUBSUB, data)
        except Exception as exc:  # observability must never break the caller
            log.warning("event publish failed (redis unavailable?): %s", exc)
        log.info("[%s] %s", ev.tag, ev.message)
        return ev

    def read(self, last_id: str = "$", count: int = 100) -> list[tuple[str, Event]]:
        """Non-blocking read of events newer than ``last_id``."""
        if last_id == "$":
            return []
        resp = self.redis.xread({keys.PIPELINE_EVENTS: last_id}, count=count)
        out: list[tuple[str, Event]] = []
        for _stream, entries in resp or []:
            for entry_id, fields in entries:
                out.append((entry_id, Event.model_validate_json(fields["data"])))
        return out

    def recent_with_ids(self, count: int = 100) -> list[tuple[str, Event]]:
        entries = self.redis.xrevrange(keys.PIPELINE_EVENTS, count=count)
        return [(i, Event.model_validate_json(f["data"])) for i, f in reversed(entries)]

    def recent(self, count: int = 100) -> list[Event]:
        return [e for _, e in self.recent_with_ids(count)]


def set_state(redis: Any, state: PipelineState) -> None:
    try:
        redis.set(keys.PIPELINE_STATE, PipelineState(state).value)
    except Exception as exc:
        log.warning("could not set pipeline state: %s", exc)


def get_state(redis: Any) -> PipelineState:
    raw = redis.get(keys.PIPELINE_STATE)
    try:
        return PipelineState(raw) if raw else PipelineState.HEALTHY
    except ValueError:
        return PipelineState.HEALTHY


__all__ = ["EventBus", "set_state", "get_state", "keys"]
