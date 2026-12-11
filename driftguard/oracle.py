"""Synthetic regime-shift data generator with a deterministic ground-truth oracle.

* ``f1`` — the normal decision rule.
* ``f2`` — the post-drift rule (concept drift), used by the ``severe`` mode.
Covariate shift is controlled by ``mean_shift`` (in units of each feature's std)
and ``var_scale`` (multiplier on each feature's std).
"""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

Regime = Literal["f1", "f2"]

# base distribution parameters (mean, std) for continuous features
BASE_PARAMS: dict[str, tuple[float, float]] = {
    "amount": (100.0, 30.0),
    "tenure": (36.0, 12.0),
    "velocity": (5.0, 2.0),
    "balance": (2_000.0, 600.0),
}
CHANNEL_PROBS: dict[str, float] = {"web": 0.4, "mobile": 0.35, "pos": 0.2, "atm": 0.05}

MODE_PRESETS: dict[str, dict[str, float | str]] = {
    "normal": {"mean_shift": 0.0, "var_scale": 1.0, "regime": "f1"},
    "moderate": {"mean_shift": 0.6, "var_scale": 1.2, "regime": "f1"},
    "severe": {"mean_shift": 1.5, "var_scale": 1.5, "regime": "f2"},
}


def generate(
    n: int,
    *,
    mean_shift: float = 0.0,
    var_scale: float = 1.0,
    regime: Regime = "f1",
    seed: int | None = None,
) -> pd.DataFrame:
    """Return ``n`` rows with FEATURE_COLUMNS plus an oracle ``label`` column."""
    raise NotImplementedError


def generate_mode(
    n: int,
    mode: str,
    *,
    mean_shift: float | None = None,
    var_scale: float | None = None,
    seed: int | None = None,
) -> pd.DataFrame:
    """Generate using a MODE_PRESETS entry; explicit shift params override the preset."""
    raise NotImplementedError


def label(df: pd.DataFrame, regime: Regime, *, seed: int | None = None) -> np.ndarray:
    """Ground-truth oracle: map features to {0,1} under the given regime."""
    raise NotImplementedError
