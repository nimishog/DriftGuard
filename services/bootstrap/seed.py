"""Bootstrap: baseline training data, reference distribution and Champion v1."""

from __future__ import annotations

from driftguard.adapters.storage import StorageAdapter
from driftguard.schemas import ActiveModel


def seed(
    data_storage: StorageAdapter,
    model_storage: StorageAdapter,
    *,
    n_train: int = 4000,
    n_reference: int = 1000,
    random_state: int = 42,
    force: bool = False,
) -> ActiveModel:
    """Idempotent unless ``force``. Writes baseline_train.parquet, reference.parquet,
    references/reference_v1.parquet, model_v1.joblib, active_model.json, history.json."""
    raise NotImplementedError


def main() -> int:
    raise NotImplementedError
