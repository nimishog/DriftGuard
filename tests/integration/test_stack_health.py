"""All seven components up, wired over driftguard_net with strict mount isolation."""

import pytest

from tests.integration.conftest import compose

pytestmark = pytest.mark.integration


def test_serving_api_healthy(api):
    s = api.get("/health/status").json()
    assert s["redis"] == "up" and s["model_version"] == "v1"


def test_frontend_served():
    import httpx

    assert httpx.get("http://localhost:5173", timeout=10).status_code == 200


def test_registry_is_read_only_inside_serving_api():
    r = compose("exec", "-T", "serving-api", "touch", "/app/models/hack", check=False)
    assert r.returncode != 0


def test_monitor_has_docker_socket_and_rw_data():
    assert compose("exec", "-T", "monitor", "test", "-S", "/var/run/docker.sock", check=False).returncode == 0
    assert compose("exec", "-T", "monitor", "touch", "/app/data/.probe", check=False).returncode == 0
    assert compose("exec", "-T", "monitor", "touch", "/app/models/.probe", check=False).returncode != 0


def test_prometheus_metrics_exposed(api):
    text = api.get("/metrics").text
    assert "prediction_latency_seconds" in text and "active_model_version" in text
