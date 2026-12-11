"""Hot-path inference + non-blocking telemetry."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from driftguard import streams
from driftguard.metrics import PREDICTION_LATENCY
from driftguard.schemas import PredictRequest, PredictResponse
from services.serving_api.app.context import AppContext

log = logging.getLogger("driftguard.api")


class ModelUnavailableError(RuntimeError):
    pass


def predict_core(ctx: AppContext, req: PredictRequest) -> tuple[PredictResponse, dict[str, Any]]:
    served = ctx.hotswap.served()  # one reference read: model + version are consistent
    if served.model is None:
        raise ModelUnavailableError("no active model loaded")
    t0 = time.perf_counter()
    features = req.features()
    proba = served.scorer(features)
    latency_s = time.perf_counter() - t0
    PREDICTION_LATENCY.observe(latency_s)
    latency_ms = latency_s * 1000
    ctx.latency.record(latency_ms)
    resp = PredictResponse(
        prediction=int(proba >= 0.5),
        probability=round(proba, 6),
        model_version=served.version or "unknown",
        request_id=req.request_id or uuid.uuid4().hex,
        latency_ms=round(latency_ms, 4),
    )
    record = {
        "request_id": resp.request_id,
        "features": features,
        "prediction": resp.prediction,
        "probability": resp.probability,
        "latency_ms": resp.latency_ms,
        "model_version": resp.model_version,
        "ts": time.time(),
    }
    return resp, record


def log_record(ctx: AppContext, record: dict[str, Any]) -> None:
    """BackgroundTask: append to feature_stream. Redis failures are logged and swallowed."""
    try:
        streams.log_prediction(
            ctx.redis, record, maxlen=ctx.settings.stream_maxlen, ttl=ctx.settings.label_ttl_seconds
        )
    except Exception as exc:
        log.warning("feature logging skipped, redis unavailable: %s", exc)
    if ctx.inline is not None:
        try:
            ctx.inline.add(record)
        except Exception as exc:
            log.warning("inline drift evaluation failed: %s", exc)
