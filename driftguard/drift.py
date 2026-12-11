"""Statistical drift math: two-sample KS for continuous features, PSI for categorical/binned.

KS thresholds are family-wise: with ``ks_correction="bonferroni"`` each of the k continuous
features is tested at ``alpha / k`` so a clean window raises a false alarm with
probability <= alpha (instead of 1-(1-alpha)^k ~ 19% for k=4).
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

from driftguard.schemas import DRIFT_METHODS, DriftReport, FeatureDrift, Histogram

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
    ks_correction: str = "bonferroni"  # or "none"

    @property
    def ks_feature_threshold(self) -> float:
        k = sum(1 for m in self.methods.values() if m == "ks")
        if self.ks_correction == "bonferroni" and k > 1:
            return self.ks_pvalue_threshold / k
        return self.ks_pvalue_threshold

    @classmethod
    def from_settings(cls, settings) -> DriftConfig:  # type: ignore[no-untyped-def]
        return cls(
            ks_pvalue_threshold=settings.ks_pvalue_threshold,
            psi_threshold=settings.psi_threshold,
            psi_warning=settings.psi_warning,
        )


def _clean(x: Sequence | np.ndarray) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    return arr[~np.isnan(arr)]


def _fmt(v: float) -> str:
    return f"{v:.4g}"


def ks_feature(
    feature: str,
    ref: Sequence[float] | np.ndarray,
    live: Sequence[float] | np.ndarray,
    *,
    p_threshold: float = 0.05,
    bins: int = 20,
) -> FeatureDrift:
    """Two-sample Kolmogorov-Smirnov test (scipy.stats.ks_2samp). NaNs are dropped."""
    r, lv = _clean(ref), _clean(live)
    if r.size == 0 or lv.size == 0:
        raise ValueError(f"{feature}: KS test needs non-empty reference and live samples")
    res = ks_2samp(r, lv)
    stat, p = float(res.statistic), float(res.pvalue)
    lo, hi = float(min(r.min(), lv.min())), float(max(r.max(), lv.max()))
    edges = np.histogram_bin_edges(r, bins=bins, range=(lo, hi))
    ref_counts, _ = np.histogram(r, bins=edges)
    live_counts, _ = np.histogram(lv, bins=edges)
    centers = (edges[:-1] + edges[1:]) / 2
    breached = p < p_threshold
    return FeatureDrift(
        feature=feature,
        method="ks",
        statistic=stat,
        p_value=p,
        psi=None,
        threshold=p_threshold,
        severity="alert" if breached else "ok",
        breached=breached,
        histogram=Histogram(
            bins=[_fmt(c) for c in centers],
            ref=(ref_counts / r.size).tolist(),
            live=(live_counts / lv.size).tolist(),
        ),
    )


def psi(expected: Sequence[float], actual: Sequence[float], eps: float = PSI_EPS) -> float:
    """Population Stability Index between two proportion vectors (eps-smoothed)."""
    e, a = np.asarray(expected, dtype=float), np.asarray(actual, dtype=float)
    if e.shape != a.shape:
        raise ValueError(f"PSI needs equal-length vectors, got {e.shape} vs {a.shape}")
    e, a = np.clip(e, eps, None), np.clip(a, eps, None)
    return float(np.sum((a - e) * np.log(a / e)))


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
    if categorical:
        r = pd.Series(np.asarray(ref, dtype=object)).dropna().astype(str)
        lv = pd.Series(np.asarray(live, dtype=object)).dropna().astype(str)
        if r.empty or lv.empty:
            raise ValueError(f"{feature}: PSI needs non-empty samples")
        labels = list(dict.fromkeys([*pd.unique(r), *sorted(set(lv) - set(r))]))
        rp = r.value_counts(normalize=True).reindex(labels, fill_value=0).to_numpy()
        lp = lv.value_counts(normalize=True).reindex(labels, fill_value=0).to_numpy()
    else:
        r, lv = _clean(ref), _clean(live)
        if r.size == 0 or lv.size == 0:
            raise ValueError(f"{feature}: PSI needs non-empty samples")
        edges = np.unique(np.quantile(r, np.linspace(0, 1, bins + 1)))
        inner = edges[1:-1]
        rp = np.bincount(np.searchsorted(inner, r, side="right"), minlength=len(inner) + 1) / r.size
        lp = np.bincount(np.searchsorted(inner, lv, side="right"), minlength=len(inner) + 1) / lv.size
        bounds = [-np.inf, *inner, np.inf]
        labels = [
            f"<{_fmt(bounds[i + 1])}" if i == 0 else
            f"≥{_fmt(bounds[i])}" if i == len(bounds) - 2 else
            f"{_fmt(bounds[i])}–{_fmt(bounds[i + 1])}"
            for i in range(len(bounds) - 1)
        ]
    value = psi(rp, lp)
    severity = "alert" if value >= threshold else "warning" if value >= warning else "ok"
    return FeatureDrift(
        feature=feature,
        method="psi",
        statistic=value,
        p_value=None,
        psi=value,
        threshold=threshold,
        severity=severity,  # type: ignore[arg-type]
        breached=severity == "alert",
        histogram=Histogram(bins=[str(b) for b in labels], ref=list(map(float, rp)), live=list(map(float, lp))),
    )


def evaluate_window(
    reference: pd.DataFrame,
    window: pd.DataFrame,
    config: DriftConfig | None = None,
    *,
    window_id: str | None = None,
) -> DriftReport:
    """Evaluate every configured feature; ``any_breach`` iff some feature is ``alert``."""
    cfg = config or DriftConfig()
    t0 = time.perf_counter()
    for f in cfg.methods:
        for name, frame in (("reference", reference), ("window", window)):
            if f not in frame.columns:
                raise KeyError(f"{name} is missing feature column {f!r}")
    results: dict[str, FeatureDrift] = {}
    ks_thr = cfg.ks_feature_threshold
    for f, method in cfg.methods.items():
        if method == "ks":
            results[f] = ks_feature(f, reference[f], window[f], p_threshold=ks_thr, bins=cfg.ks_bins)
        else:
            results[f] = psi_feature(
                f, reference[f], window[f], categorical=f in cfg.categorical,
                bins=cfg.psi_bins, threshold=cfg.psi_threshold, warning=cfg.psi_warning,
            )
    breached = [f for f, r in results.items() if r.breached]
    return DriftReport(
        window_id=window_id or uuid.uuid4().hex[:12],
        n=len(window),
        features=results,
        any_breach=bool(breached),
        breached_features=breached,
        compute_ms=(time.perf_counter() - t0) * 1000,
    )
