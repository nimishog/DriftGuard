"""Pipeline event bus (Redis Stream ``pipeline_events`` + Pub/Sub) and pipeline state."""

from __future__ import annotations

from typing import Any

from driftguard import keys
from driftguard.schemas import Event, PipelineState


class EventBus:
    def __init__(self, redis: Any, maxlen: int = 5000) -> None:
        raise NotImplementedError

    def publish(self, tag: str, type: str, message: str, payload: dict | None = None) -> Event:
        """XADD to pipeline_events and PUBLISH; never raises on Redis failure."""
        raise NotImplementedError

    def read(self, last_id: str = "$", count: int = 100) -> list[tuple[str, Event]]:
        """Non-blocking read of events newer than ``last_id``."""
        raise NotImplementedError

    def recent(self, count: int = 100) -> list[Event]:
        raise NotImplementedError


def set_state(redis: Any, state: PipelineState) -> None:
    raise NotImplementedError


def get_state(redis: Any) -> PipelineState:
    raise NotImplementedError


__all__ = ["EventBus", "set_state", "get_state", "keys"]
