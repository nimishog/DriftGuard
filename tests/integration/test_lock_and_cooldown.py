"""Infinite-loop safeguards and self-healing under trainer crashes."""

import time

import pytest

from tests.integration.conftest import (
    all_events,
    simulate,
    trainer_containers,
    wait_for_event,
    wait_until,
)

pytestmark = pytest.mark.integration


def test_burst_of_drift_spawns_exactly_one_trainer(fresh_stack):
    api = fresh_stack
    t0 = time.time()
    simulate(api, "severe", 800, seed=10)  # 4 drifted windows in quick succession
    wait_for_event(api, "model_reloaded", after=t0)
    evs = [e for e in all_events(api) if e["ts"] >= t0]
    assert len([e for e in evs if e["type"] == "trainer_spawned"]) == 1
    assert [e for e in evs if e["type"] == "retrain_skipped"]


def test_crashed_trainer_lock_expires_and_pipeline_recovers(fresh_stack, docker_client):
    api = fresh_stack
    t0 = time.time()
    simulate(api, "severe", 200, seed=11)
    wait_for_event(api, "trainer_spawned", after=t0)
    [c] = wait_until(lambda: trainer_containers(docker_client), timeout=30)
    c.kill()
    assert api.get("/health/status").json()["lock"]["held"] is True
    wait_until(lambda: not api.get("/health/status").json()["lock"]["held"], timeout=60, interval=1)
    t1 = time.time()
    simulate(api, "severe", 200, seed=12)
    wait_for_event(api, "trainer_spawned", after=t1)
