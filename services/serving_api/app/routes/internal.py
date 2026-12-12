from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from driftguard.registry import ModelNotFoundError
from driftguard.schemas import ReloadRequest, RollbackRequest
from services.serving_api.app.auth import require_admin
from services.serving_api.app.hotswap import IncompatibleModelError

router = APIRouter(prefix="/internal", dependencies=[Depends(require_admin)])


def _swap(ctx, version: str, source: str, ok_type: str, verb: str) -> dict:  # type: ignore[no-untyped-def]
    try:
        res = ctx.swap_to(version, source)
    except ModelNotFoundError as exc:
        raise HTTPException(404, f"model {version} not found in registry") from exc
    except IncompatibleModelError as exc:
        ctx.bus.publish("SERVE", "reload_failed", f"Refused to swap to {version}: {exc}", {"version": version})
        raise HTTPException(409, str(exc)) from exc
    body = {"version": res.version, "previous_version": res.previous_version,
            "duration_ms": round(res.duration_s * 1000, 3)}
    msg = f"{verb} {res.previous_version} → {res.version} in {body['duration_ms']:.1f} ms (zero downtime)"
    ctx.bus.publish("SERVE", ok_type, msg, body)
    return body


@router.post("/reload")
def reload(request: Request, body: ReloadRequest | None = None) -> dict:
    ctx = request.app.state.ctx
    version = (body.version if body else None) or ctx.resolve_active_version()
    if version is None:
        raise HTTPException(404, "no active model in registry")
    return _swap(ctx, version, "reload", "model_reloaded", "Hot-swapped")


@router.post("/rollback")
def rollback(body: RollbackRequest, request: Request) -> dict:
    ctx = request.app.state.ctx
    if body.version == ctx.hotswap.version:
        raise HTTPException(409, f"{body.version} is already active")
    if not ctx.registry.artifact_exists(body.version):
        raise HTTPException(404, f"model {body.version} not found in registry")
    return _swap(ctx, body.version, "rollback", "model_rollback", "Rolled back")
