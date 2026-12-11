"""Distributed retraining mutex + post-deployment cooldown (Redis)."""

from __future__ import annotations

import time
import uuid
from typing import Any

from driftguard import keys

# delete the key only if we still own it (avoids releasing a lock re-acquired after TTL expiry)
_RELEASE_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


class RetrainLock:
    """``SET retraining_lock <job_id> NX EX ttl``; release is compare-and-delete (Lua)."""

    def __init__(self, redis: Any, ttl: int = 600, key: str = keys.RETRAIN_LOCK) -> None:
        self.redis = redis
        self.ttl = ttl
        self.key = key

    def acquire(self, job_id: str | None = None) -> str | None:
        job_id = job_id or uuid.uuid4().hex
        return job_id if self.redis.set(self.key, job_id, nx=True, ex=self.ttl) else None

    def release(self, job_id: str) -> bool:
        return bool(self.redis.eval(_RELEASE_LUA, 1, self.key, job_id))

    def status(self) -> dict[str, Any]:
        holder = self.redis.get(self.key)
        if holder is None:
            return {"held": False, "holder": None, "ttl": None}
        ttl = self.redis.ttl(self.key)
        return {"held": True, "holder": holder, "ttl": int(ttl) if ttl and ttl > 0 else None}


class Cooldown:
    """Blocks retraining for ``seconds`` after the last trainer run finished."""

    def __init__(self, redis: Any, seconds: float = 60, key: str = keys.LAST_DEPLOY_TS) -> None:
        self.redis = redis
        self.seconds = seconds
        self.key = key

    def mark(self, ts: float | None = None) -> None:
        self.redis.set(self.key, repr(time.time() if ts is None else ts))

    def remaining(self, now: float | None = None) -> float:
        raw = self.redis.get(self.key)
        if raw is None:
            return 0.0
        now = time.time() if now is None else now
        return max(0.0, float(raw) + self.seconds - now)

    def active(self, now: float | None = None) -> bool:
        return self.remaining(now) > 0
