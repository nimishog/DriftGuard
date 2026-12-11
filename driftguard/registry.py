"""Versioned model registry on top of a StorageAdapter.

Files: ``model_v{N}.joblib`` (immutable), ``active_model.json``, ``history.json``.
Every write goes through ``StorageAdapter.atomic_write`` (tmp file + ``os.replace`` locally).
"""

from __future__ import annotations

import time
from typing import Any

from driftguard import modeling
from driftguard.adapters.storage import StorageAdapter
from driftguard.schemas import ActiveModel, HistoryEntry, ModelStatus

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

    # -- reads ------------------------------------------------------------
    def get_active(self) -> ActiveModel | None:
        if not self.storage.exists(ACTIVE_FILE):
            return None
        return ActiveModel.model_validate(self.storage.read_json(ACTIVE_FILE))

    def history(self) -> list[HistoryEntry]:
        if not self.storage.exists(HISTORY_FILE):
            return []
        return [HistoryEntry.model_validate(h) for h in self.storage.read_json(HISTORY_FILE)]

    def next_version(self) -> str:
        nums = [version_number(h.version) for h in self.history()]
        nums += [
            version_number(k[len("model_"):-len(".joblib")])
            for k in self.storage.list("model_")
            if k.endswith(".joblib")
        ]
        return f"v{max(nums, default=0) + 1}"

    def artifact_exists(self, version: str) -> bool:
        return self.storage.exists(artifact_key(version))

    def load_model(self, version: str) -> Any:
        try:
            return modeling.loads(self.storage.read_bytes(artifact_key(version)))
        except FileNotFoundError:
            raise ModelNotFoundError(version) from None

    # -- writes -----------------------------------------------------------
    def save_artifact(self, version: str, model: Any) -> str:
        """Atomically write ``model_{version}.joblib`` (tmp + os.replace). Returns the key."""
        key = artifact_key(version)
        self.storage.atomic_write(key, modeling.dumps(model))
        return key

    def _write_history(self, entries: list[HistoryEntry]) -> None:
        self.storage.write_json(HISTORY_FILE, [e.model_dump(mode="json") for e in entries])

    def _activate(self, version: str, validation_score: float | None) -> ActiveModel:
        prev = self.get_active()
        active = ActiveModel(
            active_version=version,
            previous_version=prev.active_version if prev and prev.active_version != version else
            (prev.previous_version if prev else None),
            artifact_path=artifact_key(version),
            validation_score=validation_score,
            promoted_at=time.time(),
        )
        self.storage.write_json(ACTIVE_FILE, active.model_dump(mode="json"))
        return active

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
        if model is not None:
            self.save_artifact(version, model)
        elif not self.artifact_exists(version):
            raise ModelNotFoundError(version)
        history = [h for h in self.history() if h.version != version]
        for h in history:
            if h.status == ModelStatus.ACTIVE:
                h.status = ModelStatus.ARCHIVED
        history.append(
            HistoryEntry(
                version=version,
                trigger_cause=trigger_cause,
                champion_score=champion_score,
                challenger_score=validation_score,
                status=ModelStatus.ACTIVE,
                metrics=metrics or {},
            )
        )
        # history first, pointer last: the pointer flip is the commit point
        self._write_history(history)
        return self._activate(version, validation_score)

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
        entry = HistoryEntry(
            version=version,
            trigger_cause=trigger_cause,
            champion_score=champion_score,
            challenger_score=challenger_score,
            status=ModelStatus.REJECTED,
            metrics=metrics or {},
        )
        self._write_history([*[h for h in self.history() if h.version != version], entry])
        return entry

    def set_active(self, version: str) -> ActiveModel:
        """Point active_model.json at an existing artifact (rollback reconciliation)."""
        if not self.artifact_exists(version):
            raise ModelNotFoundError(version)
        history = self.history()
        score = None
        for h in history:
            if h.version == version:
                h.status = ModelStatus.ACTIVE
                score = h.challenger_score
            elif h.status == ModelStatus.ACTIVE:
                h.status = ModelStatus.ARCHIVED
        self._write_history(history)
        return self._activate(version, score)
