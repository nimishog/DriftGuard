import os

import pytest

UI = os.environ.get("DRIFTGUARD_UI", "http://localhost:5173")


@pytest.fixture(scope="session")
def base_url():
    return UI


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1440, "height": 900}}
