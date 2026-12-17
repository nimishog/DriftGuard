"""Generates the documentation screenshots in docs/screenshots/ (`make screenshots`).

Expects the stack to be up; drives a severe-drift run so every panel is populated.
"""

import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import Browser, expect

from tests.e2e.conftest import reset_stack

pytestmark = pytest.mark.e2e
OUT = Path(__file__).resolve().parents[2] / "docs" / "screenshots"


def _top(page) -> None:
    """Scroll to top so sticky headers are not frozen mid-page in full-page captures."""
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)


def _charts_settled(page) -> None:
    """Charts redraw (animated from zero) on every drift window: wait until series are drawn."""
    page.wait_for_function(
        "document.querySelectorAll('[data-testid=drift-histogram] .recharts-bar-rectangle').length > 0"
        " && document.querySelectorAll('[data-testid=drift-trend] .recharts-line-curve').length > 0",
        timeout=30_000,
    )
    page.wait_for_timeout(2500)  # let the bar/line animations finish


def _full_page_shot(page, path, charts: bool = False) -> None:
    """Full-page capture without the resize Playwright's full_page does mid-shot (responsive
    charts redraw from zero on resize): grow the viewport to the page height first, settle, shoot."""
    _top(page)
    original = page.viewport_size
    height = page.evaluate("document.documentElement.scrollHeight")
    page.set_viewport_size({"width": original["width"], "height": height})
    if charts:
        _charts_settled(page)
    else:
        page.wait_for_timeout(800)
    page.screenshot(path=path)
    page.set_viewport_size(original)


def _wait_until_ready_to_retrain(timeout: float = 90) -> None:
    """A clean batch can (~4% of windows) raise a false alarm whose challenger the gate rejects,
    which starts the 60 s cooldown. Wait for no cooldown and no lock before injecting drift."""
    import json
    import time
    import urllib.request

    api = os.environ.get("DRIFTGUARD_API", "http://localhost:8000")
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = json.loads(urllib.request.urlopen(f"{api}/health/status", timeout=5).read())
        if s["cooldown_remaining"] == 0 and not s["lock"]["held"]:
            return
        time.sleep(1)
    raise AssertionError("pipeline still cooling down")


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
    reset_stack()


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_landing_screenshots(browser: Browser, base_url, theme):
    OUT.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, theme)
    page.goto(base_url + "/")
    page.add_style_tag(content="header{position:static !important}")  # keep the sticky nav off element shots
    page.wait_for_timeout(800)
    page.screenshot(path=OUT / f"landing-hero-{theme}.png")
    page.get_by_test_id("features").scroll_into_view_if_needed()
    page.wait_for_timeout(600)
    page.get_by_test_id("features").screenshot(path=OUT / f"landing-features-{theme}.png")
    page.get_by_test_id("architecture").screenshot(path=OUT / f"landing-architecture-{theme}.png")
    _full_page_shot(page, OUT / f"landing-full-{theme}.png")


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
    _full_page_shot(page, OUT / "app-idle-dark.png")

    _wait_until_ready_to_retrain()
    page.get_by_test_id("btn-severe").click()
    # the pipeline heals in ~3 s, so any non-Healthy state proves the transition was observed
    expect(page.get_by_test_id("state-pill")).to_have_text(re.compile("Drift Detected|Retraining|Hot-Swapping"), timeout=60_000)
    _charts_settled(page)
    page.get_by_test_id("drift-panel").screenshot(path=OUT / "app-drift-dark.png")
    expect(page.get_by_test_id("model-badge")).to_contain_text("v2", timeout=120_000)
    _full_page_shot(page, OUT / "app-healed-dark.png", charts=True)
    page.get_by_test_id("registry-panel").screenshot(path=OUT / "app-registry-dark.png")
    page.get_by_test_id("event-log-toggle").click()
    page.wait_for_timeout(500)
    page.get_by_test_id("event-log-panel").screenshot(path=OUT / "app-eventlog-dark.png")
    page.get_by_test_id("event-log-toggle").click()
    _top(page)
    page.get_by_text("Live F1").hover()
    page.wait_for_timeout(300)
    page.screenshot(path=OUT / "app-tooltip-dark.png", clip={"x": 0, "y": 0, "width": 1440, "height": 330})

    light = new_page(browser, "light")
    light.goto(base_url + "/app")
    expect(light.get_by_test_id("model-badge")).to_contain_text("v2", timeout=15_000)
    _full_page_shot(light, OUT / "app-healed-light.png", charts=True)
