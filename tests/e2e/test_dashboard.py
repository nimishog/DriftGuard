"""Browser E2E: landing page -> Mission Control -> live self-healing run."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import reset_stack

pytestmark = pytest.mark.e2e


def test_landing_explains_project_and_links_to_app(page: Page, base_url):
    page.goto(base_url + "/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Models that heal themselves")
    expect(page.get_by_test_id("feature-card")).to_have_count(6)
    page.get_by_test_id("cta-launch").first.click()
    expect(page).to_have_url(re.compile(r"/app$"))
    expect(page.get_by_test_id("status-banner")).to_be_visible()


def test_severe_drift_heals_live(page: Page, base_url):
    reset_stack()
    page.goto(base_url + "/app")
    expect(page.get_by_test_id("model-badge")).to_contain_text("v1", timeout=15_000)
    page.get_by_test_id("btn-severe").click()
    # the pipeline heals in ~3 s, so any non-Healthy state proves the transition was observed
    expect(page.get_by_test_id("state-pill")).to_have_text(re.compile("Drift Detected|Retraining|Hot-Swapping"), timeout=60_000)
    expect(page.get_by_test_id("model-badge")).to_contain_text("v2", timeout=120_000)
    expect(page.get_by_test_id("state-pill")).to_contain_text("Healthy", timeout=30_000)
    toggle = page.get_by_test_id("event-log-toggle")
    if toggle.count():
        toggle.click()  # long logs collapse to the latest rows
    log = page.get_by_test_id("event-log")
    for tag in ["[DRIFT]", "[DOCKER]", "[GATE]", "[SERVE]"]:
        expect(log).to_contain_text(tag)
    expect(page.get_by_test_id("registry-table")).to_contain_text("v2")
