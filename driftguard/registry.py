"""Versioned model registry on top of a StorageAdapter.

Files: ``model_v{N}.joblib`` (immutable), ``active_model.json``, ``history.json``.
"""

from __future__ import annotations

from typing import Any

from driftguard.adapters.storage import StorageAdapter
from driftguard.schemas import ActiveModel, HistoryEntry

ACTIVE_FILE = "active_model.json"
HISTORY_FILE = "history.json"


class ModelNotFoundError(LookupError):
    pass


def artifact_key(version: str) -> str:
    return f"model_{version}.joblib"


def version_number(version: str) -> int:
    return int(version.lstrip("v"))


class ModelRegistry:
    def __init__(self, storage: StorageAdapter) -> None:
        self.storage = storage

    def get_active(self) -> ActiveModel | None:
        raise NotImplementedError

    def history(self) -> list[HistoryEntry]:
        raise NotImplementedError

    def next_version(self) -> str:
        raise NotImplementedError

    def artifact_exists(self, version: str) -> bool:
        raise NotImplementedError

    def save_artifact(self, version: str, model: Any) -> str:
        """Atomically write ``model_{version}.joblib`` (tmp + os.replace). Returns the key."""
        raise NotImplementedError

    def load_model(self, version: str) -> Any:
        raise NotImplementedError

    def promote(
        self,
        version: str,
        model: Any | None = None,
        *,
        validation_score: float | None,
        trigger_cause: str,
        champion_score: float | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> ActiveModel:
        """Make ``version`` active: write artifact (if given), active_model.json, history."""
        raise NotImplementedError

    def reject(
        self,
        version: str,
        *,
        challenger_score: float,
        champion_score: float | None,
        trigger_cause: str,
        metrics: dict[str, Any] | None = None,
    ) -> HistoryEntry:
        """Record a Rejected candidate; active_model.json is untouched."""
        raise NotImplementedError

    def set_active(self, version: str) -> ActiveModel:
        """Point active_model.json at an existing artifact (rollback reconciliation)."""
        raise NotImplementedError
