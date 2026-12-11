"""Shared data contracts (see docs/CONTRACTS.md)."""

from __future__ import annotations

import time
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Feature schema
# ---------------------------------------------------------------------------
CONTINUOUS_FEATURES: tuple[str, ...] = ("amount", "tenure", "velocity", "balance")
CATEGORICAL_FEATURES: tuple[str, ...] = ("channel",)
BINNED_FEATURES: tuple[str, ...] = ("hour",)
FEATURE_COLUMNS: tuple[str, ...] = CONTINUOUS_FEATURES + CATEGORICAL_FEATURES + BINNED_FEATURES
CHANNELS: tuple[str, ...] = ("web", "mobile", "pos", "atm")
LABEL_COLUMN = "label"

# drift method per feature
DRIFT_METHODS: dict[str, Literal["ks", "psi"]] = {
    **{f: "ks" for f in CONTINUOUS_FEATURES},
    **{f: "psi" for f in CATEGORICAL_FEATURES + BINNED_FEATURES},
}

Channel = Literal["web", "mobile", "pos", "atm"]
SimMode = Literal["normal", "moderate", "severe"]


class PipelineState(StrEnum):
    HEALTHY = "Healthy"
    DRIFT_DETECTED = "Drift Detected"
    RETRAINING = "Retraining"
    HOT_SWAPPING = "Hot-Swapping"


class ModelStatus(StrEnum):
    ACTIVE = "Active"
    ARCHIVED = "Archived"
    REJECTED = "Rejected"


EventTag = Literal["STREAM", "DRIFT", "DOCKER", "GATE", "SERVE"]
EVENT_TAGS: tuple[str, ...] = ("STREAM", "DRIFT", "DOCKER", "GATE", "SERVE")


# ---------------------------------------------------------------------------
# Serving API
# ---------------------------------------------------------------------------
class PredictRequest(BaseModel):
    amount: float
    tenure: float
    velocity: float
    balance: float
    channel: Channel
    hour: int = Field(ge=0, le=23)
    request_id: str | None = None

    def features(self) -> dict[str, Any]:
        return {c: getattr(self, c) for c in FEATURE_COLUMNS}


class PredictResponse(BaseModel):
    prediction: int
    probability: float
    model_version: str
    request_id: str
    latency_ms: float


class FeedbackItem(BaseModel):
    request_id: str
    label: int = Field(ge=0, le=1)


class FeedbackRequest(BaseModel):
    items: list[FeedbackItem] = Field(min_length=1)


class SimulateRequest(BaseModel):
    mode: SimMode = "normal"
    n: int = Field(default=200, ge=1, le=20_000)
    mean_shift: float | None = Field(default=None, ge=-5, le=5)
    var_scale: float | None = Field(default=None, gt=0, le=5)
    seed: int | None = None


class ReloadRequest(BaseModel):
    version: str | None = None


class RollbackRequest(BaseModel):
    version: str


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------
class Event(BaseModel):
    ts: float = Field(default_factory=time.time)
    tag: EventTag
    type: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
class ActiveModel(BaseModel):
    active_version: str
    previous_version: str | None = None
    artifact_path: str
    validation_score: float | None = None
    promoted_at: float = Field(default_factory=time.time)


class ActivePointer(BaseModel):
    """Live pointer stored in Redis key ``driftguard:active_version``."""

    version: str
    artifact_path: str
    promoted_at: float = Field(default_factory=time.time)
    source: Literal["bootstrap", "promotion", "rollback", "reload"] = "promotion"


class HistoryEntry(BaseModel):
    version: str
    trigger_cause: str
    champion_score: float | None = None
    challenger_score: float | None = None
    status: ModelStatus
    created_at: float = Field(default_factory=time.time)
    metrics: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Drift
# ---------------------------------------------------------------------------
class Histogram(BaseModel):
    bins: list[str]
    ref: list[float]
    live: list[float]


class FeatureDrift(BaseModel):
    feature: str
    method: Literal["ks", "psi"]
    statistic: float
    p_value: float | None = None
    psi: float | None = None
    threshold: float
    severity: Literal["ok", "warning", "alert"]
    breached: bool
    histogram: Histogram

    @property
    def value(self) -> float:
        """The number plotted on trend charts: p-value for KS, PSI for PSI."""
        return float(self.p_value if self.method == "ks" else self.psi)  # type: ignore[arg-type]


class DriftReport(BaseModel):
    window_id: str
    ts: float = Field(default_factory=time.time)
    n: int
    features: dict[str, FeatureDrift]
    any_breach: bool
    breached_features: list[str] = Field(default_factory=list)
    compute_ms: float = 0.0
