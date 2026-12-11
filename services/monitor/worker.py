"""Drift Monitor & Orchestrator (control plane worker)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from driftguard.adapters.storage import StorageAdapter
from driftguard.adapters.trigger import RetrainJob, RetrainTriggerAdapter
from driftguard.config import Settings
from driftguard.schemas import DriftReport


@dataclass
class WindowOutcome:
    report: DriftReport
    batch_path: str
    action: Literal["none", "cooldown", "locked", "triggered", "trigger_failed"]
    job: RetrainJob | None = None


class DriftMonitor:
    def __init__(
        self,
        settings: Settings,
        *,
        redis: Any,
        data_storage: StorageAdapter,
        model_storage: StorageAdapter,
        trigger: RetrainTriggerAdapter,
        consumer: str = "monitor-1",
    ) -> None:
        raise NotImplementedError

    def poll_once(self, block_ms: int | None = 1000) -> list[WindowOutcome]:
        """Consume available stream entries; process every full window."""
        raise NotImplementedError

    def process_window(self, records: list[dict[str, Any]]) -> WindowOutcome:
        raise NotImplementedError

    def load_reference(self) -> Any:
        """Reference for the active version (references/reference_{v}.parquet), else reference.parquet."""
        raise NotImplementedError

    def run_forever(self) -> None:
        raise NotImplementedError


def main() -> int:
    raise NotImplementedError
