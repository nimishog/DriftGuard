"""Integration fixtures — run against `make up` (docker compose stack, test overrides)."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import time
from collections.abc import Callable
from typing import Any

import docker
import httpx
import pytest

API = os.environ.get("DRIFTGUARD_API", "http://localhost:8000")
def _compose_cmd() -> str:
    has_plugin = subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0
    return "docker compose" if has_plugin else "docker-compose"


COMPOSE = os.environ.get(
    "DRIFTGUARD_COMPOSE", f"{_compose_cmd()} -f docker-compose.yml -f docker-compose.test.yml"
).split()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))


def compose(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run([*COMPOSE, *args], cwd=ROOT, capture_output=True, text=True, check=check)


def wait_healthy(timeout: float = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{API}/health/status", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    pytest.fail(f"Serving API at {API} not healthy after {timeout}s — run `make up-test` first")


@pytest.fixture(scope="session")
def api() -> httpx.Client:
    wait_healthy()
    with httpx.Client(base_url=API, timeout=30) as c:
        yield c


@pytest.fixture(scope="session")
def docker_client():
    return docker.from_env()


@pytest.fixture
def fresh_stack(api, docker_client):
    """Reset Redis + registry + feature store, restart the hot path, re-seed v1.

    Trainers still running from a previous test are killed first so they cannot
    promote into the freshly seeded registry.
    """
    for c in trainer_containers(docker_client):
        with contextlib.suppress(docker.errors.APIError):
            c.kill()
    compose("exec", "-T", "redis", "redis-cli", "FLUSHALL")
    compose("run", "--rm", "init", "python", "-m", "services.bootstrap.seed", "--force")
    compose("restart", "serving-api", "monitor")
    wait_healthy()
    return api


def all_events(api: httpx.Client) -> list[dict[str, Any]]:
    r = api.get("/events/stream", params={"last_id": "0", "limit": 5000, "timeout": 0.5})
    return [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]


def wait_for_event(api: httpx.Client, type_: str, timeout: float = 120, after: float = 0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for ev in all_events(api):
            if ev["type"] == type_ and ev["ts"] >= after:
                return ev
        time.sleep(1)
    raise AssertionError(f"event {type_!r} not seen within {timeout}s")


def simulate(api: httpx.Client, mode: str, n: int = 400, seed: int | None = None) -> None:
    assert api.post("/simulate/batch", json={"mode": mode, "n": n, "seed": seed}).status_code == 202


def trainer_containers(docker_client) -> list:
    return docker_client.containers.list(all=True, filters={"label": "driftguard.job_id"})


def wait_until(pred: Callable[[], Any], timeout: float = 60, interval: float = 0.2) -> Any:
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = pred()
        if v:
            return v
        time.sleep(interval)
    raise AssertionError("condition not met in time")


def promote_v2(api: httpx.Client) -> None:
    t0 = time.time()
    simulate(api, "severe", 400, seed=101)
    wait_for_event(api, "model_reloaded", after=t0)
