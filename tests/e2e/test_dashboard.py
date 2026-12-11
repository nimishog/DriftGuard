"""Browser E2E: landing page -> Mission Control -> live self-healing run."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.integration.conftest import compose, wait_healthy

pytestmark = pytest.mark.e2e


def test_landing_explains_project_and_links_to_app(page: Page, base_url):
    page.goto(base_url + "/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Models that heal themselves")
    expect(page.get_by_test_id("feature-card")).to_have_count(6)
    page.get_by_test_id("cta-launch").first.click()
    expect(page).to_have_url(re.compile(r"/app$"))
    expect(page.get_by_test_id("status-banner")).to_be_visible()


def test_severe_drift_heals_live(page: Page, base_url):
    compose("exec", "-T", "redis", "redis-cli", "FLUSHALL")
    compose("run", "--rm", "init", "python", "-m", "services.bootstrap.seed", "--force")
    compose("restart", "serving-api", "monitor")
    wait_healthy()
    page.goto(base_url + "/app")
    expect(page.get_by_test_id("model-badge")).to_contain_text("v1", timeout=15_000)
    page.get_by_test_id("btn-severe").click()
    expect(page.get_by_test_id("state-pill")).to_contain_text("Retraining", timeout=60_000)
    expect(page.get_by_test_id("model-badge")).to_contain_text("v2", timeout=120_000)
    expect(page.get_by_test_id("state-pill")).to_contain_text("Healthy", timeout=30_000)
    log = page.get_by_test_id("event-log")
    for tag in ["[DRIFT]", "[DOCKER]", "[GATE]", "[SERVE]"]:
        expect(log).to_contain_text(tag)
    expect(page.get_by_test_id("registry-table")).to_contain_text("v2")
