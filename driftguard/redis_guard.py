"""Circuit breaker around a redis client.

redis-py retries with backoff on connection errors (seconds per call). When Redis is down,
telemetry and status calls must not stall: after one failure the breaker opens and every
call fails fast with ``RedisUnavailable`` until ``cooldown`` seconds pass (half-open retry).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import redis as redis_lib

log = logging.getLogger("driftguard.redis")

_TRANSIENT = (redis_lib.exceptions.ConnectionError, redis_lib.exceptions.TimeoutError, OSError)


class RedisUnavailable(redis_lib.exceptions.ConnectionError):
    pass


class GuardedRedis:
    def __init__(self, client: Any, cooldown: float = 5.0) -> None:
        self._client = client
        self._cooldown = cooldown
        self._open_until = 0.0
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return time.monotonic() >= self._open_until

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._client, name)
        if not callable(attr):
            return attr

        def guarded(*args: Any, **kwargs: Any) -> Any:
            if not self.available:
                raise RedisUnavailable("redis circuit open")
            try:
                return attr(*args, **kwargs)
            except _TRANSIENT as exc:
                with self._lock:
                    if self.available:
                        log.warning("redis unavailable, opening circuit for %.0fs: %s", self._cooldown, exc)
                    self._open_until = time.monotonic() + self._cooldown
                raise

        return guarded
