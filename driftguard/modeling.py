"""Model construction, training and scoring shared by bootstrap, trainer and benchmarks."""

from __future__ import annotations

import io
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from driftguard.schemas import CHANNELS, CONTINUOUS_FEATURES, FEATURE_COLUMNS, LABEL_COLUMN


def hour_cyclic(x: Any) -> np.ndarray:
    """Encode hour-of-day on the unit circle (module-level so pipelines pickle)."""
    h = np.asarray(x, dtype=float).reshape(-1, 1)
    return np.hstack([np.sin(2 * np.pi * h / 24), np.cos(2 * np.pi * h / 24)])


def build_pipeline() -> Pipeline:
    """Scale continuous, one-hot channel, cyclic hour -> LogisticRegression."""
    pre = ColumnTransformer(
        [
            ("num", StandardScaler(), list(CONTINUOUS_FEATURES)),
            ("cat", OneHotEncoder(categories=[list(CHANNELS)], handle_unknown="ignore"), ["channel"]),
            ("hour", FunctionTransformer(hour_cyclic), ["hour"]),
        ]
    )
    return Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=2000))])


def to_frame(rows: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Coerce request dicts / frames to a frame with FEATURE_COLUMNS in order."""
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows))
    missing = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(f"missing feature columns: {missing}")
    return df[list(FEATURE_COLUMNS)]


def train_model(df: pd.DataFrame, sample_weight: np.ndarray | None = None) -> Pipeline:
    """Fit a fresh pipeline on ``df`` (FEATURE_COLUMNS + label)."""
    model = build_pipeline()
    kwargs = {"clf__sample_weight": sample_weight} if sample_weight is not None else {}
    model.fit(to_frame(df), df[LABEL_COLUMN].astype(int).to_numpy(), **kwargs)
    return model


def score_model(model: Any, df: pd.DataFrame) -> dict[str, float]:
    """Return {"f1", "accuracy"} of ``model`` on labelled ``df``."""
    y = df[LABEL_COLUMN].astype(int).to_numpy()
    pred = model.predict(to_frame(df))
    return {
        "f1": float(f1_score(y, pred, zero_division=0)),
        "accuracy": float(accuracy_score(y, pred)),
    }


def dumps(model: Any) -> bytes:
    buf = io.BytesIO()
    joblib.dump(model, buf)
    return buf.getvalue()


def loads(data: bytes) -> Any:
    return joblib.load(io.BytesIO(data))


class FastLinearScorer:
    """Pure-numpy scorer compiled from our sklearn Pipeline.

    Avoids per-request pandas/ColumnTransformer overhead on the hot path (~50x faster)
    while producing the same probabilities as ``pipeline.predict_proba``.
    """

    def __init__(self, pipeline: Pipeline) -> None:
        pre: ColumnTransformer = pipeline.named_steps["pre"]
        clf: LogisticRegression = pipeline.named_steps["clf"]
        scaler: StandardScaler = pre.named_transformers_["num"]
        ohe: OneHotEncoder = pre.named_transformers_["cat"]
        self.mean = np.asarray(scaler.mean_, dtype=float)
        self.scale = np.asarray(scaler.scale_, dtype=float)
        self.categories = {c: i for i, c in enumerate(ohe.categories_[0])}
        coef = np.asarray(clf.coef_[0], dtype=float)
        k, n_cat = len(CONTINUOUS_FEATURES), len(self.categories)
        self.w_num = coef[:k]
        self.w_cat = coef[k:k + n_cat]
        self.w_hour = coef[k + n_cat:k + n_cat + 2]
        self.bias = float(clf.intercept_[0])

    def __call__(self, features: dict[str, Any]) -> float:
        x = np.fromiter((features[c] for c in CONTINUOUS_FEATURES), dtype=float, count=len(CONTINUOUS_FEATURES))
        z = self.bias + float(np.dot((x - self.mean) / self.scale, self.w_num))
        idx = self.categories.get(features["channel"])
        if idx is not None:
            z += self.w_cat[idx]
        h = 2 * np.pi * float(features["hour"]) / 24
        z += self.w_hour[0] * np.sin(h) + self.w_hour[1] * np.cos(h)
        return float(1.0 / (1.0 + np.exp(-z)))


def compile_scorer(model: Any):  # type: ignore[no-untyped-def]
    """Return ``f(features_dict) -> P(y=1)``; fast path for our pipeline, generic otherwise."""
    try:
        return FastLinearScorer(model)
    except (AttributeError, KeyError, TypeError, IndexError):
        def generic(features: dict[str, Any]) -> float:
            return float(model.predict_proba(to_frame([features]))[0, 1])
        return generic
