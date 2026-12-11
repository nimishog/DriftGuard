import os

import pytest

UI = os.environ.get("DRIFTGUARD_UI", "http://localhost:5173")


def reset_stack() -> None:
    """Fresh Redis + registry (v1). Set DRIFTGUARD_E2E_RESET=0 when the host did it (`make reset`)."""
    if os.environ.get("DRIFTGUARD_E2E_RESET", "1") == "0":
        return
    from tests.integration.conftest import compose, wait_healthy

    compose("exec", "-T", "redis", "redis-cli", "FLUSHALL")
    compose("run", "--rm", "init", "python", "-m", "services.bootstrap.seed", "--force")
    compose("restart", "serving-api", "monitor")
    wait_healthy()


@pytest.fixture(scope="session")
def base_url():
    return UI


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1440, "height": 900}}
