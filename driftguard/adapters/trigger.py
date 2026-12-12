"""RetrainTriggerAdapter: how the control plane launches an ephemeral trainer."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from driftguard.config import Settings


class TriggerError(RuntimeError):
    """Launching the trainer failed."""


@dataclass
class RetrainJob:
    job_id: str
    target_version: str
    window_path: str
    trigger_cause: str = "drift"
    drift_summary: dict[str, Any] = field(default_factory=dict)

    def to_env(self) -> dict[str, str]:
        return {
            "JOB_ID": self.job_id,
            "TARGET_VERSION": self.target_version,
            "WINDOW_PATH": self.window_path,
            "TRIGGER_CAUSE": self.trigger_cause,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RetrainTriggerAdapter(ABC):
    @abstractmethod
    def trigger(self, job: RetrainJob) -> dict[str, Any]:
        """Launch training for ``job``; return handle info (container id, run url, ...)."""


class DockerTrigger(RetrainTriggerAdapter):
    """Docker-out-of-Docker: spawn a sibling trainer container via the host socket."""

    def __init__(self, settings: Settings, client: Any = None) -> None:
        self.settings = settings
        if client is None:
            import docker

            client = docker.from_env()
        self.client = client

    def _env(self, job: RetrainJob) -> dict[str, str]:
        s = self.settings
        env = job.to_env()
        for f in fields(s):
            env[f"DRIFTGUARD_{f.name.upper()}"] = str(getattr(s, f.name))
        env["DRIFTGUARD_DATA_DIR"] = "/app/data"
        env["DRIFTGUARD_MODELS_DIR"] = "/app/models"
        env.pop("DRIFTGUARD_GITHUB_TOKEN", None)
        env.pop("DRIFTGUARD_R2_SECRET_ACCESS_KEY", None)
        return env

    def trigger(self, job: RetrainJob) -> dict[str, Any]:
        s = self.settings
        try:
            container = self.client.containers.run(
                s.trainer_image,
                detach=True,
                name=f"driftguard-trainer-{job.job_id[:12]}",
                network=s.docker_network,
                mem_limit=s.trainer_mem_limit,
                nano_cpus=s.trainer_nano_cpus,
                auto_remove=True,
                volumes={
                    s.data_volume: {"bind": "/app/data", "mode": "rw"},
                    s.models_volume: {"bind": "/app/models", "mode": "rw"},
                },
                environment=self._env(job),
                labels={"driftguard.job_id": job.job_id, "driftguard.role": "trainer"},
            )
        except Exception as exc:  # docker.errors.* and transport errors
            raise TriggerError(f"failed to spawn trainer: {exc}") from exc
        return {
            "container_id": container.id,
            "image": s.trainer_image,
            "network": s.docker_network,
            "mem_limit": s.trainer_mem_limit,
            "nano_cpus": s.trainer_nano_cpus,
        }


class GitHubDispatchTrigger(RetrainTriggerAdapter):
    """Cloud mode: fire a ``repository_dispatch`` webhook that runs the trainer on Actions."""

    EVENT_TYPE = "driftguard-retrain"

    def __init__(self, settings: Settings, http: Any = None) -> None:
        self.settings = settings
        if http is None:
            import httpx

            http = httpx.Client(timeout=10)
        self.http = http

    def trigger(self, job: RetrainJob) -> dict[str, Any]:
        url = f"https://api.github.com/repos/{self.settings.github_repo}/dispatches"
        try:
            r = self.http.post(
                url,
                json={"event_type": self.EVENT_TYPE, "client_payload": job.to_dict()},
                headers={
                    "Authorization": f"Bearer {self.settings.github_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
        except Exception as exc:
            raise TriggerError(f"repository_dispatch failed: {exc}") from exc
        if r.status_code >= 300:
            raise TriggerError(f"repository_dispatch returned HTTP {r.status_code}")
        return {"dispatched": True, "repo": self.settings.github_repo, "event_type": self.EVENT_TYPE}


def build_trigger(settings: Settings) -> RetrainTriggerAdapter:
    if settings.mode in ("cloud", "lambda"):
        return GitHubDispatchTrigger(settings)
    return DockerTrigger(settings)
