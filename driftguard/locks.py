"""Distributed retraining mutex + post-deployment cooldown (Redis)."""

from __future__ import annotations

from typing import Any

from driftguard import keys


class RetrainLock:
    """``SET retraining_lock <job_id> NX EX ttl``; release is compare-and-delete (Lua)."""

    def __init__(self, redis: Any, ttl: int = 600, key: str = keys.RETRAIN_LOCK) -> None:
        raise NotImplementedError

    def acquire(self, job_id: str | None = None) -> str | None:
        raise NotImplementedError

    def release(self, job_id: str) -> bool:
        raise NotImplementedError

    def status(self) -> dict[str, Any]:
        """{"held": bool, "holder": str|None, "ttl": int|None}"""
        raise NotImplementedError


class Cooldown:
    def __init__(self, redis: Any, seconds: float = 60, key: str = keys.LAST_DEPLOY_TS) -> None:
        raise NotImplementedError

    def mark(self, ts: float | None = None) -> None:
        raise NotImplementedError

    def remaining(self, now: float | None = None) -> float:
        raise NotImplementedError

    def active(self, now: float | None = None) -> bool:
        raise NotImplementedError
