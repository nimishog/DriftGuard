from __future__ import annotations

import json
import time

from fastapi import APIRouter, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from driftguard import keys, metrics
from driftguard.drift import DriftConfig
from driftguard.events import get_state
from driftguard.locks import Cooldown, RetrainLock
from driftguard.registry import version_number
from driftguard.schemas import DRIFT_METHODS, FEATURE_COLUMNS, DriftReport, ModelStatus
from services.serving_api.app.telemetry import rolling_metrics

router = APIRouter()


def _validation_score(ctx, version: str | None) -> float | None:  # type: ignore[no-untyped-def]
    if version is None:
        return None
    for h in ctx.registry.history():
        if h.version == version:
            return h.challenger_score
    return None


@router.get("/health/status")
def health_status(request: Request) -> dict:
    ctx = request.app.state.ctx
    ctx.maybe_sync_pointer()  # lambda: the dashboard polls this, so it also picks up promotions
    version = ctx.hotswap.version
    body = {
        "status": "ok" if version else "degraded",
        "model_version": version,
        "pipeline_state": "Healthy",
        "validation_score": _validation_score(ctx, version),
        "live_metrics": {"accuracy": None, "f1": None, "n": 0},
        "latency_ms": ctx.latency.percentiles(),
        "lock": {"held": False, "holder": None, "ttl": None},
        "cooldown_remaining": 0.0,
        "redis": "down",
    }
    body.update(_redis_status(ctx))
    return body


def _redis_status(ctx) -> dict:  # type: ignore[no-untyped-def]
    """Redis-backed status fields, cached for ``status_cache_seconds`` (serverless redis is billed per command)."""
    ttl = ctx.settings.status_cache_seconds
    now = time.monotonic()
    cached = getattr(ctx, "_status_cache", None)
    if ttl and cached and cached[0] > now:
        return cached[1]
    r = ctx.redis
    out: dict = {"redis": "down"}
    try:
        if getattr(r, "available", True):
            pairs = [tuple(map(int, p.split(","))) for p in r.lrange(keys.FEEDBACK_RECENT, 0, -1)]
            out = {
                "pipeline_state": get_state(r).value,
                "lock": RetrainLock(r).status(),
                "cooldown_remaining": round(Cooldown(r, ctx.settings.cooldown_seconds).remaining(), 1),
                "live_metrics": rolling_metrics(pairs),  # type: ignore[arg-type]
                "redis": "up",
            }
    except Exception:
        out = {"redis": "down"}
    if ttl:
        ctx._status_cache = (now + ttl, out)
    return out


@router.get("/metrics/drift")
def drift_metrics(request: Request, feature: str = FEATURE_COLUMNS[0]) -> dict:
    ctx = request.app.state.ctx
    if feature not in FEATURE_COLUMNS:
        raise HTTPException(404, f"unknown feature {feature!r}")
    cfg = DriftConfig.from_settings(ctx.settings)
    method = DRIFT_METHODS[feature]
    body = {
        "feature": feature,
        "features": list(FEATURE_COLUMNS),
        "method": method,
        "threshold": cfg.ks_feature_threshold if method == "ks" else cfg.psi_threshold,
        "latest": None,
        "histogram": None,
        "trend": [],
    }
    try:
        raw = ctx.redis.get(keys.DRIFT_LATEST)
        if raw:
            fd = DriftReport.model_validate_json(raw).features.get(feature)
            if fd is not None:
                body["latest"] = fd.model_dump()
                body["histogram"] = fd.histogram.model_dump()
        hist = ctx.redis.lrange(keys.drift_history_key(feature), 0, -1)
        body["trend"] = [json.loads(h) for h in reversed(hist)]
    except Exception:
        pass
    return body


@router.get("/models")
def models(request: Request) -> dict:
    ctx = request.app.state.ctx
    active = ctx.hotswap.version
    rows = []
    for h in sorted(ctx.registry.history(), key=lambda h: version_number(h.version)):
        status = h.status
        if status != ModelStatus.REJECTED:
            status = ModelStatus.ACTIVE if h.version == active else ModelStatus.ARCHIVED
        rows.append({
            "version": h.version,
            "trigger_cause": h.trigger_cause,
            "champion_score": h.champion_score,
            "challenger_score": h.challenger_score,
            "status": status.value,
            "created_at": h.created_at,
            "is_active": h.version == active,
            "metrics": h.metrics,
        })
    latest = max(rows, key=lambda r: r["created_at"], default=None)
    return {"active_version": active, "models": rows, "latest_run": latest}


@router.get("/metrics")
def prometheus(request: Request) -> Response:
    ctx = request.app.state.ctx
    try:  # mirror the monitor's latest drift scores so one scrape target has everything
        raw = ctx.redis.get(keys.DRIFT_LATEST)
        if raw:
            metrics.record_drift(DriftReport.model_validate_json(raw))
    except Exception:
        pass
    return Response(generate_latest(metrics.REGISTRY), media_type=CONTENT_TYPE_LATEST)
