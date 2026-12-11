"""Distributed retraining mutex + cooldown guard."""

import time

import pytest
from freezegun import freeze_time

from driftguard import keys
from driftguard.locks import Cooldown, RetrainLock

pytestmark = pytest.mark.unit


def test_acquire_returns_job_id(redis):
    assert RetrainLock(redis).acquire("job-1") == "job-1"
    assert redis.get(keys.RETRAIN_LOCK) == "job-1"


def test_acquire_generates_job_id(redis):
    job = RetrainLock(redis).acquire()
    assert job and redis.get(keys.RETRAIN_LOCK) == job


def test_lock_uses_ttl(redis):
    RetrainLock(redis, ttl=600).acquire("job-1")
    assert 590 < redis.ttl(keys.RETRAIN_LOCK) <= 600


def test_second_acquire_fails_and_keeps_holder(redis):
    lock = RetrainLock(redis)
    lock.acquire("job-1")
    assert lock.acquire("job-2") is None
    assert redis.get(keys.RETRAIN_LOCK) == "job-1"


def test_release_is_compare_and_delete(redis):
    lock = RetrainLock(redis)
    lock.acquire("job-1")
    assert lock.release("job-2") is False
    assert redis.get(keys.RETRAIN_LOCK) == "job-1"
    assert lock.release("job-1") is True
    assert redis.get(keys.RETRAIN_LOCK) is None
    assert lock.release("job-1") is False


def test_status(redis):
    lock = RetrainLock(redis)
    assert lock.status() == {"held": False, "holder": None, "ttl": None}
    lock.acquire("job-1")
    s = lock.status()
    assert s["held"] is True and s["holder"] == "job-1" and 0 < s["ttl"] <= 600


def test_lock_self_heals_after_ttl(redis):
    lock = RetrainLock(redis, ttl=1)
    lock.acquire("crashed-trainer")
    time.sleep(1.2)
    assert lock.acquire("job-2") == "job-2"


def test_cooldown_never_marked(redis):
    c = Cooldown(redis, seconds=60)
    assert c.active() is False
    assert c.remaining() == 0


def test_cooldown_window(redis):
    c = Cooldown(redis, seconds=60)
    c.mark(ts=1000.0)
    assert c.active(now=1030.0) is True
    assert c.remaining(now=1030.0) == pytest.approx(30.0)
    assert c.active(now=1061.0) is False
    assert c.remaining(now=1061.0) == 0


def test_cooldown_uses_wall_clock(redis):
    c = Cooldown(redis, seconds=60)
    with freeze_time("2026-12-11 12:00:00") as frozen:
        c.mark()
        frozen.tick(30)
        assert c.active()
        frozen.tick(31)
        assert not c.active()
