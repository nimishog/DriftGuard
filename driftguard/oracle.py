"""Synthetic regime-shift data generator with a deterministic ground-truth oracle.

* ``f1`` — the normal decision rule.
* ``f2`` — the post-drift rule (concept drift), used by the ``severe`` mode.

Covariate shift is controlled by ``mean_shift`` (in units of each feature's std) and
``var_scale`` (multiplier on each feature's std). Shifts also move the categorical
channel mix toward ATM traffic and the hour-of-day peak toward late night.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

from driftguard.schemas import CHANNELS, CONTINUOUS_FEATURES, FEATURE_COLUMNS, LABEL_COLUMN

Regime = Literal["f1", "f2"]

# base distribution parameters (mean, std) for continuous features
BASE_PARAMS: dict[str, tuple[float, float]] = {
    "amount": (100.0, 30.0),
    "tenure": (36.0, 12.0),
    "velocity": (5.0, 2.0),
    "balance": (2_000.0, 600.0),
}
CHANNEL_PROBS: dict[str, float] = {"web": 0.4, "mobile": 0.35, "pos": 0.2, "atm": 0.05}
_CHANNEL_SHIFT = np.array([-0.3, -0.1, 0.2, 0.9])  # logit drift per unit of mean_shift
HOUR_PEAK, HOUR_SD = 14.0, 4.0

MODE_PRESETS: dict[str, dict[str, float | str]] = {
    "normal": {"mean_shift": 0.0, "var_scale": 1.0, "regime": "f1"},
    "moderate": {"mean_shift": 0.6, "var_scale": 1.2, "regime": "f1"},
    "severe": {"mean_shift": 1.5, "var_scale": 1.5, "regime": "f2"},
}

# linear oracle weights on standardized features
_W = {
    "f1": {"amount": 1.4, "velocity": 1.0, "tenure": -0.8, "balance": 0.0, "bias": 0.0,
           "channel": {"web": 0.2, "mobile": 0.0, "pos": -0.3, "atm": 0.8}, "hour": 0.5},
    "f2": {"amount": -1.2, "velocity": 0.8, "tenure": 0.0, "balance": 1.2, "bias": -1.0,
           "channel": {"web": -0.2, "mobile": 0.3, "pos": 0.8, "atm": -0.5}, "hour": -0.5},
}
NOISE_SD = 0.35


def _z(df: pd.DataFrame, f: str) -> np.ndarray:
    mu, sd = BASE_PARAMS[f]
    return (df[f].to_numpy(dtype=float) - mu) / sd


def _score(df: pd.DataFrame, regime: Regime) -> np.ndarray:
    w = _W[regime]
    s = np.full(len(df), float(w["bias"]))  # type: ignore[arg-type]
    for f in CONTINUOUS_FEATURES:
        s += float(w[f]) * _z(df, f)  # type: ignore[arg-type]
    s += df["channel"].map(w["channel"]).to_numpy(dtype=float)  # type: ignore[arg-type]
    s += float(w["hour"]) * np.cos(2 * np.pi * (df["hour"].to_numpy(dtype=float) - 2) / 24)  # type: ignore[arg-type]
    return s


def label(df: pd.DataFrame, regime: Regime, *, seed: int | None = None) -> np.ndarray:
    """Ground-truth oracle: map features to {0,1} under the given regime."""
    if regime not in _W:
        raise ValueError(f"unknown regime {regime!r}")
    noise = np.random.default_rng(seed).normal(0, NOISE_SD, len(df))
    return (_score(df, regime) + noise > 0).astype(int)


def generate(
    n: int,
    *,
    mean_shift: float = 0.0,
    var_scale: float = 1.0,
    regime: Regime = "f1",
    seed: int | None = None,
) -> pd.DataFrame:
    """Return ``n`` rows with FEATURE_COLUMNS plus an oracle ``label`` column."""
    rng = np.random.default_rng(seed)
    data: dict[str, np.ndarray] = {}
    for f in CONTINUOUS_FEATURES:
        mu, sd = BASE_PARAMS[f]
        data[f] = rng.normal(mu + mean_shift * sd, sd * var_scale, n)
    logits = np.log(np.array(list(CHANNEL_PROBS.values()))) + mean_shift * _CHANNEL_SHIFT
    probs = np.exp(logits) / np.exp(logits).sum()
    data["channel"] = rng.choice(np.array(CHANNELS), n, p=probs)
    hours = rng.normal(HOUR_PEAK + 4 * mean_shift, HOUR_SD * var_scale, n)
    data["hour"] = np.mod(np.rint(hours), 24).astype(np.int64)
    df = pd.DataFrame(data)[list(FEATURE_COLUMNS)]
    df[LABEL_COLUMN] = label(df, regime, seed=int(rng.integers(0, 2**31 - 1)))
    return df


def resolve_mode(mode: str, mean_shift: float | None = None, var_scale: float | None = None) -> dict:
    if mode not in MODE_PRESETS:
        raise ValueError(f"unknown mode {mode!r}; expected one of {sorted(MODE_PRESETS)}")
    p = dict(MODE_PRESETS[mode])
    if mean_shift is not None:
        p["mean_shift"] = float(mean_shift)
    if var_scale is not None:
        p["var_scale"] = float(var_scale)
    return {"mean_shift": float(p["mean_shift"]), "var_scale": float(p["var_scale"]), "regime": p["regime"]}


def generate_mode(
    n: int,
    mode: str,
    *,
    mean_shift: float | None = None,
    var_scale: float | None = None,
    seed: int | None = None,
) -> pd.DataFrame:
    """Generate using a MODE_PRESETS entry; explicit shift params override the preset."""
    p = resolve_mode(mode, mean_shift, var_scale)
    return generate(n, seed=seed, **p)
