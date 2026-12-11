"""Statistical drift math: two-sample KS for continuous features, PSI for categorical/binned."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from driftguard.schemas import DRIFT_METHODS, DriftReport, FeatureDrift

PSI_EPS = 1e-4


@dataclass(frozen=True)
class DriftConfig:
    methods: Mapping[str, str] = field(default_factory=lambda: dict(DRIFT_METHODS))
    ks_pvalue_threshold: float = 0.05
    psi_threshold: float = 0.25
    psi_warning: float = 0.10
    ks_bins: int = 20
    psi_bins: int = 10
    categorical: Sequence[str] = ("channel",)


def ks_feature(
    feature: str,
    ref: Sequence[float] | np.ndarray,
    live: Sequence[float] | np.ndarray,
    *,
    p_threshold: float = 0.05,
    bins: int = 20,
) -> FeatureDrift:
    """Two-sample Kolmogorov-Smirnov test (scipy.stats.ks_2samp). NaNs are dropped."""
    raise NotImplementedError


def psi(expected: Sequence[float], actual: Sequence[float], eps: float = PSI_EPS) -> float:
    """Population Stability Index between two proportion vectors (eps-smoothed)."""
    raise NotImplementedError


def psi_feature(
    feature: str,
    ref: Sequence | np.ndarray,
    live: Sequence | np.ndarray,
    *,
    categorical: bool,
    bins: int = 10,
    threshold: float = 0.25,
    warning: float = 0.10,
) -> FeatureDrift:
    """PSI over categories (categorical) or reference-quantile bins (numeric)."""
    raise NotImplementedError


def evaluate_window(
    reference: pd.DataFrame,
    window: pd.DataFrame,
    config: DriftConfig | None = None,
    *,
    window_id: str | None = None,
) -> DriftReport:
    """Evaluate every configured feature; ``any_breach`` iff some feature is ``alert``."""
    raise NotImplementedError
