"""RetrainTriggerAdapter: how the control plane launches an ephemeral trainer."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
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
        raise NotImplementedError

    def trigger(self, job: RetrainJob) -> dict[str, Any]:
        raise NotImplementedError


class GitHubDispatchTrigger(RetrainTriggerAdapter):
    """Cloud mode: fire a ``repository_dispatch`` webhook that runs the trainer on Actions."""

    EVENT_TYPE = "driftguard-retrain"

    def __init__(self, settings: Settings, http: Any = None) -> None:
        raise NotImplementedError

    def trigger(self, job: RetrainJob) -> dict[str, Any]:
        raise NotImplementedError


def build_trigger(settings: Settings) -> RetrainTriggerAdapter:
    raise NotImplementedError
