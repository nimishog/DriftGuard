"""DooD trainer runs with hard resource caps and leaves no orphans."""

import time

import pytest

from tests.integration.conftest import simulate, trainer_containers, wait_for_event, wait_until

pytestmark = pytest.mark.integration


def test_trainer_container_is_capped_and_auto_removed(fresh_stack, docker_client):
    api = fresh_stack
    t0 = time.time()
    simulate(api, "severe", 200, seed=20)
    [c] = wait_until(lambda: trainer_containers(docker_client), timeout=60)
    hc = c.attrs["HostConfig"]
    assert hc["Memory"] == 2 * 1024**3
    assert hc["NanoCpus"] == 2_000_000_000
    assert hc["AutoRemove"] is True
    assert hc["NetworkMode"] == "driftguard_net"
    wait_for_event(api, "challenger_promoted", after=t0)
    wait_until(lambda: not trainer_containers(docker_client), timeout=30)
