"""Generates the documentation screenshots in docs/screenshots/ (`make screenshots`).

Expects the stack to be up; drives a severe-drift run so every panel is populated.
"""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, expect

from tests.integration.conftest import compose, wait_healthy

pytestmark = pytest.mark.e2e
OUT = Path(__file__).resolve().parents[2] / "docs" / "screenshots"


def new_page(browser: Browser, theme: str, mobile: bool = False):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844} if mobile else {"width": 1440, "height": 900},
        device_scale_factor=2 if mobile else 1,
        color_scheme=theme,
        reduced_motion="reduce",
    )
    ctx.add_init_script(f"localStorage.setItem('driftguard-theme', '{theme}')")
    return ctx.new_page()


@pytest.fixture(scope="module")
def populated():
    compose("exec", "-T", "redis", "redis-cli", "FLUSHALL")
    compose("run", "--rm", "init", "python", "-m", "services.bootstrap.seed", "--force")
    compose("restart", "serving-api", "monitor")
    wait_healthy()


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_landing_screenshots(browser: Browser, base_url, theme):
    OUT.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, theme)
    page.goto(base_url + "/")
    page.wait_for_timeout(800)
    page.screenshot(path=OUT / f"landing-hero-{theme}.png")
    page.get_by_test_id("features").scroll_into_view_if_needed()
    page.wait_for_timeout(600)
    page.get_by_test_id("features").screenshot(path=OUT / f"landing-features-{theme}.png")
    page.get_by_test_id("architecture").screenshot(path=OUT / f"landing-architecture-{theme}.png")
    page.screenshot(path=OUT / f"landing-full-{theme}.png", full_page=True)


def test_landing_mobile_screenshot(browser: Browser, base_url):
    page = new_page(browser, "dark", mobile=True)
    page.goto(base_url + "/")
    page.wait_for_timeout(800)
    page.screenshot(path=OUT / "landing-mobile.png")


def test_app_screenshots(browser: Browser, base_url, populated):
    page = new_page(browser, "dark")
    page.goto(base_url + "/app")
    expect(page.get_by_test_id("model-badge")).to_contain_text("v1", timeout=15_000)
    page.get_by_test_id("btn-normal").click()
    page.wait_for_timeout(4000)
    page.screenshot(path=OUT / "app-idle-dark.png", full_page=True)

    page.get_by_test_id("btn-severe").click()
    expect(page.get_by_test_id("state-pill")).to_contain_text("Retraining", timeout=60_000)
    page.get_by_test_id("drift-panel").screenshot(path=OUT / "app-drift-dark.png")
    expect(page.get_by_test_id("model-badge")).to_contain_text("v2", timeout=120_000)
    page.wait_for_timeout(1500)
    page.screenshot(path=OUT / "app-healed-dark.png", full_page=True)
    page.get_by_test_id("registry-panel").screenshot(path=OUT / "app-registry-dark.png")
    page.get_by_test_id("event-log-panel").screenshot(path=OUT / "app-eventlog-dark.png")

    light = new_page(browser, "light")
    light.goto(base_url + "/app")
    expect(light.get_by_test_id("model-badge")).to_contain_text("v2", timeout=15_000)
    light.wait_for_timeout(1500)
    light.screenshot(path=OUT / "app-healed-light.png", full_page=True)
