"""Model construction, training and scoring shared by bootstrap, trainer and benchmarks."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def build_pipeline() -> Any:
    """sklearn Pipeline: scale continuous, one-hot channel, cyclic hour -> LogisticRegression."""
    raise NotImplementedError


def to_frame(rows: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Coerce request dicts / frames to a frame with FEATURE_COLUMNS in order."""
    raise NotImplementedError


def train_model(df: pd.DataFrame, sample_weight: np.ndarray | None = None) -> Any:
    """Fit a fresh pipeline on ``df`` (FEATURE_COLUMNS + label)."""
    raise NotImplementedError


def score_model(model: Any, df: pd.DataFrame) -> dict[str, float]:
    """Return {"f1", "accuracy"} of ``model`` on labelled ``df``."""
    raise NotImplementedError


def dumps(model: Any) -> bytes:
    raise NotImplementedError


def loads(data: bytes) -> Any:
    raise NotImplementedError
