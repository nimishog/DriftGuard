"""Retraining-strategy comparison: replay a labelled stream window by window (test-then-train).

Every strategy sees the same stream. Each window is first *predicted* with the current model
(prequential accuracy), then its labels become available and the strategy may retrain:

* ``static``        train once on the warm-up data, never retrain
* ``scheduled-K``   retrain on the latest window every K windows, no checks
* ``every-window``  retrain on every window (upper bound on compute)
* ``driftguard``    DriftGuard's real policy: ``evaluate_window`` (KS + PSI, Bonferroni) against the
                    active reference -> cooldown -> train the challenger with the trainer's recipe
                    (latest window + baseline capped at 10% weight, 80/20 holdout) ->
                    ``evaluate_gate`` (promote iff ΔF1 >= margin) -> on promotion refresh the
                    reference + baseline to the new regime

ELEC2 also reports ``persistence`` (predict the previous label), the well-known strong baseline on
that dataset caused by label autocorrelation.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from driftguard import oracle
from driftguard.drift import DriftConfig, evaluate_window
from driftguard.modeling import train_model as train_driftguard_model
from driftguard.schemas import FEATURE_COLUMNS, LABEL_COLUMN
from services.trainer.gate import evaluate_gate


# ---------------------------------------------------------------------------- streams
@dataclass
class Stream:
    name: str
    warmup: pd.DataFrame            # features + label
    windows: list[pd.DataFrame]     # each: features + label, in time order
    features: list[str]
    drift_config: DriftConfig
    fit: Callable[[pd.DataFrame, np.ndarray | None], Any]
    regimes: list[str] = field(default_factory=list)  # optional per-window regime labels


def _f1(model: Any, df: pd.DataFrame, features: list[str]) -> float:
    return float(f1_score(df[LABEL_COLUMN], model.predict(df[features]), zero_division=0))


def synthetic_stream(seed: int, *, window: int = 200, phases: tuple[tuple[str, int], ...] = (
        ("normal", 15), ("severe", 25), ("moderate", 10), ("normal", 15))) -> Stream:
    """Regime-shift stream from the project's oracle (concept drift in the 'severe' phase)."""
    rng = np.random.default_rng(seed)
    windows, regimes = [], []
    for mode, n in phases:
        for _ in range(n):
            windows.append(oracle.generate_mode(window, mode, seed=int(rng.integers(2**31))))
            regimes.append(mode)
    return Stream(
        name="synthetic", warmup=oracle.generate(2000, seed=int(rng.integers(2**31))), windows=windows,
        features=list(FEATURE_COLUMNS), drift_config=DriftConfig(),
        fit=lambda df, w: train_driftguard_model(df, sample_weight=w), regimes=regimes,
    )


ELEC2_CONT = ["nswprice", "nswdemand", "vicprice", "vicdemand", "transfer", "period"]
ELEC2_CAT = ["day"]


def _elec2_fit(df: pd.DataFrame, w: np.ndarray | None) -> Pipeline:
    pipe = Pipeline([
        ("pre", ColumnTransformer([
            ("num", StandardScaler(), ELEC2_CONT),
            ("cat", OneHotEncoder(categories=[[str(d) for d in range(1, 8)]], handle_unknown="ignore"), ELEC2_CAT),
        ])),
        ("clf", LogisticRegression(max_iter=2000)),
    ])
    y = df[LABEL_COLUMN].to_numpy()
    if len(np.unique(y)) < 2:  # degenerate window: fall back to a constant model
        from sklearn.dummy import DummyClassifier
        return Pipeline([("clf", DummyClassifier(strategy="most_frequent"))]).fit(df[ELEC2_CONT + ELEC2_CAT], y)
    kw = {"clf__sample_weight": w} if w is not None else {}
    return pipe.fit(df[ELEC2_CONT + ELEC2_CAT], y, **kw)


def load_elec2(data_home: str, *, window: int = 200, warmup: int = 2000) -> Stream:
    """ELEC2 (Harries 1999) from OpenML, kept in chronological order."""
    from sklearn.datasets import fetch_openml

    raw = fetch_openml("electricity", version=1, as_frame=True, data_home=data_home, parser="auto").frame
    df = raw[ELEC2_CONT].astype(float).copy()
    df["day"] = raw["day"].astype(int).astype(str)
    df[LABEL_COLUMN] = (raw["class"].astype(str) == "UP").astype(int)
    df = df.reset_index(drop=True)
    rest = df.iloc[warmup:]
    windows = [rest.iloc[i:i + window].reset_index(drop=True) for i in range(0, len(rest) - window + 1, window)]
    methods = {**{c: "ks" for c in ELEC2_CONT}, **{c: "psi" for c in ELEC2_CAT}}
    return Stream(
        name="elec2", warmup=df.iloc[:warmup].reset_index(drop=True), windows=windows,
        features=ELEC2_CONT + ELEC2_CAT, drift_config=DriftConfig(methods=methods, categorical=ELEC2_CAT),
        fit=_elec2_fit,
    )


# --------------------------------------------------------------------------- replay
@dataclass
class ReplayResult:
    strategy: str
    accuracy: list[float]
    retrains: int
    promotions: int
    seconds: float

    @property
    def mean_accuracy(self) -> float:
        return float(np.mean(self.accuracy))


def _train_like_trainer(stream: Stream, window: pd.DataFrame, baseline: pd.DataFrame):
    """The trainer's recipe: 80/20 holdout from the window, baseline capped at 10% of weight."""
    y = window[LABEL_COLUMN]
    strat = y if y.value_counts().min() >= 2 else None
    tr, ho = train_test_split(window, test_size=0.2, random_state=0, stratify=strat)
    data = pd.concat([tr, baseline], ignore_index=True)
    w = np.r_[np.ones(len(tr)), np.full(len(baseline), 0.10 * len(tr) / max(len(baseline), 1))]
    return stream.fit(data, w), ho


def replay(stream: Stream, strategy: str, *, cooldown_windows: int = 1, gate_margin: float = 0.03) -> ReplayResult:
    t0 = time.perf_counter()
    cols = stream.features + [LABEL_COLUMN]
    model = stream.fit(stream.warmup[cols], None)
    reference = stream.warmup[stream.features]
    baseline = stream.warmup[cols]
    every = int(strategy.split("-")[1]) if strategy.startswith("scheduled-") else None
    if strategy.startswith("driftguard-cd"):  # e.g. driftguard-cd4 = 4-window cooldown
        cooldown_windows = int(strategy.removeprefix("driftguard-cd"))
    acc, retrains, promotions, cooldown = [], 0, 0, 0
    prev_label = int(stream.warmup[LABEL_COLUMN].iloc[-1])

    for i, win in enumerate(stream.windows):
        y = win[LABEL_COLUMN].to_numpy()
        if strategy == "persistence":
            preds = np.r_[prev_label, y[:-1]]
            prev_label = int(y[-1])
        else:
            preds = model.predict(win[stream.features])
        acc.append(float(np.mean(preds == y)))
        # --- labels for this window are now known: decide whether to retrain
        if strategy in ("static", "persistence"):
            continue
        if strategy == "every-window" or (every and (i + 1) % every == 0):
            model = stream.fit(win[cols], None)
            retrains += 1
            promotions += 1
            continue
        if strategy.startswith("driftguard"):
            if cooldown > 0:  # still cooling down after the last training run: skip this window
                cooldown -= 1
                continue
            report = evaluate_window(reference, win, stream.drift_config)
            if not report.any_breach:
                continue
            challenger, holdout = _train_like_trainer(stream, win[cols], baseline)
            retrains += 1
            cooldown = cooldown_windows
            decision = evaluate_gate(_f1(model, holdout, stream.features), _f1(challenger, holdout, stream.features), gate_margin)
            if decision.passed:
                model, promotions = challenger, promotions + 1
                reference, baseline = win[stream.features], win[cols]  # baseline refresh
    return ReplayResult(strategy, acc, retrains, promotions, time.perf_counter() - t0)


# -------------------------------------------------------------------------- statistics
def mean_ci(xs: list[float], z: float = 1.96) -> tuple[float, float, float]:
    """Mean with a normal-approximation 95% CI (t-free; used for >= 10 samples)."""
    a = np.asarray(xs, dtype=float)
    m = float(a.mean())
    if len(a) < 2:
        return m, m, m
    h = z * float(a.std(ddof=1)) / math.sqrt(len(a))
    return m, m - h, m + h


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    """Wilson score interval for a proportion k/n."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def block_bootstrap_ci(xs: list[float], block: int = 10, reps: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Moving-block bootstrap CI of the mean (respects autocorrelation between windows)."""
    a = np.asarray(xs, dtype=float)
    n = len(a)
    if n < block * 2:
        return mean_ci(xs)
    rng = np.random.default_rng(seed)
    starts = np.arange(n - block + 1)
    k = math.ceil(n / block)
    means = [np.concatenate([a[s:s + block] for s in rng.choice(starts, k)])[:n].mean() for _ in range(reps)]
    return float(a.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


# ----------------------------------------------------------------------------- suites
STRATEGIES = ("static", "scheduled-10", "every-window", "driftguard")


def compare_synthetic(seeds: int, *, phases=None) -> dict[str, Any]:
    kw = {"phases": phases} if phases else {}
    per: dict[str, list[ReplayResult]] = {s: [] for s in STRATEGIES}
    for s in range(seeds):
        stream = synthetic_stream(1000 + s, **kw)
        for strat in STRATEGIES:
            per[strat].append(replay(stream, strat))
    rows = []
    for strat, results in per.items():
        m, lo, hi = mean_ci([r.mean_accuracy for r in results])
        rows.append({
            "strategy": strat, "accuracy": m, "ci95": [lo, hi],
            "retrains": float(np.mean([r.retrains for r in results])),
            "promotions": float(np.mean([r.promotions for r in results])),
            "seconds": float(np.mean([r.seconds for r in results])),
        })
    return {"dataset": "synthetic regime-shift stream", "seeds": seeds,
            "windows": len(synthetic_stream(1000, **kw).windows), "window_size": 200, "rows": rows}


def compare_elec2(data_home: str) -> dict[str, Any]:
    stream = load_elec2(data_home)
    rows = []
    for strat in ("persistence", *STRATEGIES, "driftguard-cd4"):
        r = replay(stream, strat)
        m, lo, hi = block_bootstrap_ci(r.accuracy)
        rows.append({"strategy": strat, "accuracy": m, "ci95": [lo, hi], "retrains": r.retrains,
                     "promotions": r.promotions, "seconds": r.seconds})
    return {"dataset": "ELEC2 (OpenML 151)", "rows_total": 45312, "warmup": len(stream.warmup),
            "windows": len(stream.windows), "window_size": 200, "rows": rows}
