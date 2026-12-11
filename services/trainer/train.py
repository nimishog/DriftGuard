"""Ephemeral Trainer: train a Challenger, gate it, promote atomically or reject."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from driftguard.adapters.storage import StorageAdapter
from driftguard.adapters.trigger import RetrainJob
from driftguard.config import Settings


@dataclass
class TrainResult:
    job_id: str
    version: str
    status: Literal["promoted", "rejected", "failed"]
    champion_score: float | None
    challenger_score: float | None
    reason: str = ""


def run(
    job: RetrainJob,
    *,
    settings: Settings,
    redis: Any,
    data_storage: StorageAdapter,
    model_storage: StorageAdapter,
    http: Any = None,
) -> TrainResult:
    """Full trainer lifecycle; always releases the retraining lock."""
    raise NotImplementedError


def main() -> int:
    raise NotImplementedError
