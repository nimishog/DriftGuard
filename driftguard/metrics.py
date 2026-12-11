"""Prometheus metrics exported by the Serving API and Drift Monitor."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Gauge, Histogram

REGISTRY = CollectorRegistry(auto_describe=True)

PREDICTION_LATENCY = Histogram(
    "prediction_latency_seconds",
    "Inference latency of POST /predict",
    buckets=(0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
    registry=REGISTRY,
)
MODEL_SWAP_DURATION = Gauge(
    "model_swap_duration_seconds", "Duration of the last model hot-swap", registry=REGISTRY
)
ACTIVE_MODEL_VERSION = Gauge(
    "active_model_version", "Numeric id of the active model version (v2 -> 2)", registry=REGISTRY
)
FEATURE_DRIFT_PVALUE = Gauge(
    "feature_drift_pvalue", "Latest KS p-value per feature", ["feature"], registry=REGISTRY
)
FEATURE_DRIFT_PSI = Gauge(
    "feature_drift_psi", "Latest PSI per feature", ["feature"], registry=REGISTRY
)


def record_drift(report) -> None:  # type: ignore[no-untyped-def]
    """Update drift gauges from a DriftReport."""
    for name, fd in report.features.items():
        if fd.method == "ks" and fd.p_value is not None:
            FEATURE_DRIFT_PVALUE.labels(feature=name).set(fd.p_value)
        elif fd.psi is not None:
            FEATURE_DRIFT_PSI.labels(feature=name).set(fd.psi)
