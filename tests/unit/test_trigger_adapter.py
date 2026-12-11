"""RetrainTriggerAdapter implementations."""

import json
from unittest.mock import MagicMock, patch

import docker
import httpx
import pytest
import respx

from driftguard.adapters.trigger import (
    DockerTrigger,
    GitHubDispatchTrigger,
    RetrainJob,
    TriggerError,
    build_trigger,
)
from driftguard.config import Settings

pytestmark = pytest.mark.unit

JOB = RetrainJob(
    job_id="job-123", target_version="v2", window_path="batches/batch_1.parquet",
    trigger_cause="drift:amount,velocity",
)


def test_docker_trigger_spawns_capped_sibling_container():
    client = MagicMock()
    client.containers.run.return_value.id = "c0ffee"
    s = Settings()
    info = DockerTrigger(s, client=client).trigger(JOB)

    client.containers.run.assert_called_once()
    args, kw = client.containers.run.call_args
    image = args[0] if args else kw["image"]
    assert image == "driftguard-trainer:latest"
    assert kw["detach"] is True
    assert kw["network"] == "driftguard_net"
    assert kw["mem_limit"] == "2g"
    assert kw["nano_cpus"] == 2_000_000_000
    assert kw["auto_remove"] is True
    assert kw["volumes"] == {
        "driftguard_data_store": {"bind": "/app/data", "mode": "rw"},
        "driftguard_model_registry": {"bind": "/app/models", "mode": "rw"},
    }
    env = kw["environment"]
    assert env["JOB_ID"] == "job-123"
    assert env["TARGET_VERSION"] == "v2"
    assert env["WINDOW_PATH"] == "batches/batch_1.parquet"
    assert env["DRIFTGUARD_REDIS_URL"] == s.redis_url
    assert env["DRIFTGUARD_API_URL"] == s.api_url
    assert kw["labels"]["driftguard.job_id"] == "job-123"
    assert info["container_id"] == "c0ffee"
    assert info["mem_limit"] == "2g" and info["nano_cpus"] == 2_000_000_000


def test_docker_trigger_wraps_docker_errors():
    client = MagicMock()
    client.containers.run.side_effect = docker.errors.ImageNotFound("no image")
    with pytest.raises(TriggerError):
        DockerTrigger(Settings(), client=client).trigger(JOB)


@respx.mock
def test_github_dispatch_trigger_posts_repository_dispatch():
    route = respx.post("https://api.github.com/repos/me/driftguard/dispatches").mock(
        return_value=httpx.Response(204)
    )
    s = Settings(mode="cloud", github_repo="me/driftguard", github_token="tok")
    info = GitHubDispatchTrigger(s, http=httpx.Client()).trigger(JOB)
    req = route.calls.last.request
    body = json.loads(req.content)
    assert body["event_type"] == "driftguard-retrain"
    assert body["client_payload"]["job_id"] == "job-123"
    assert body["client_payload"]["target_version"] == "v2"
    assert req.headers["Authorization"] == "Bearer tok"
    assert info["dispatched"] is True


@respx.mock
def test_github_dispatch_failure_raises():
    respx.post("https://api.github.com/repos/me/driftguard/dispatches").mock(
        return_value=httpx.Response(401)
    )
    s = Settings(mode="cloud", github_repo="me/driftguard", github_token="bad")
    with pytest.raises(TriggerError):
        GitHubDispatchTrigger(s, http=httpx.Client()).trigger(JOB)


def test_build_trigger_selects_by_mode():
    with patch("docker.from_env", return_value=MagicMock()):
        assert isinstance(build_trigger(Settings(mode="local")), DockerTrigger)
    cloud = Settings(mode="cloud", github_repo="me/r", github_token="t")
    assert isinstance(build_trigger(cloud), GitHubDispatchTrigger)
