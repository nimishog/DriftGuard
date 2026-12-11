"""Bootstrap: baseline training data, reference distribution and Champion v1."""

from __future__ import annotations

import argparse
import logging

from driftguard import oracle
from driftguard.adapters.storage import StorageAdapter, build_storages
from driftguard.config import Settings
from driftguard.modeling import score_model, train_model
from driftguard.registry import ACTIVE_FILE, HISTORY_FILE, ModelRegistry
from driftguard.schemas import FEATURE_COLUMNS, ActiveModel

log = logging.getLogger("driftguard.seed")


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
    registry = ModelRegistry(model_storage)
    existing = registry.get_active()
    if existing is not None and not force:
        log.info("registry already seeded (active %s); skipping", existing.active_version)
        return existing
    if force:
        for key in model_storage.list():
            model_storage.delete(key)
        for key in data_storage.list():
            data_storage.delete(key)

    train = oracle.generate(n_train, seed=random_state)
    holdout = oracle.generate(1000, seed=random_state + 1)
    reference = oracle.generate(n_reference, seed=random_state + 2)[list(FEATURE_COLUMNS)]

    data_storage.write_parquet("baseline_train.parquet", train)
    data_storage.write_parquet("reference.parquet", reference)
    data_storage.write_parquet("references/reference_v1.parquet", reference)

    model = train_model(train)
    scores = score_model(model, holdout)
    active = registry.promote(
        "v1", model, validation_score=scores["f1"], trigger_cause="bootstrap", metrics=scores
    )
    log.info("seeded Champion v1 (F1 %.3f, acc %.3f)", scores["f1"], scores["accuracy"])
    return active


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(description="Seed DriftGuard baseline data + Champion v1")
    ap.add_argument("--force", action="store_true", help="wipe and re-seed")
    args = ap.parse_args(argv)
    data, models = build_storages(Settings.from_env())
    seed(data, models, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

__all__ = ["seed", "main", "ACTIVE_FILE", "HISTORY_FILE"]
