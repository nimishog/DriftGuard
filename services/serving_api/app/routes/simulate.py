from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from driftguard import streams
from driftguard.schemas import PredictRequest, SimulateRequest
from services.serving_api.app.auth import require_admin
from services.serving_api.app.inference import predict_core
from services.serving_api.app.routes.predict import record_feedback
from services.simulator.simulator import resolve_params, run_batch

router = APIRouter()
log = logging.getLogger("driftguard.api")


class InProcessClient:
    """Simulator client that calls the hot path directly (same inference code as POST /predict).

    Telemetry is buffered and written in one pipelined Redis round trip before the labels are
    sent, instead of 2 commands per prediction.
    """

    def __init__(self, ctx) -> None:  # type: ignore[no-untyped-def]
        self.ctx = ctx
        self.pending: list[dict[str, Any]] = []

    def predict(self, payload: dict[str, Any]) -> dict[str, Any]:
        resp, record = predict_core(self.ctx, PredictRequest.model_validate(payload))
        self.pending.append(record)
        return resp.model_dump()

    def flush(self) -> None:
        records, self.pending = self.pending, []
        try:
            streams.log_predictions(self.ctx.redis, records, maxlen=self.ctx.settings.stream_maxlen,
                                    ttl=self.ctx.settings.label_ttl_seconds)
        except Exception as exc:
            log.warning("simulation telemetry skipped, redis unavailable: %s", exc)
        if self.ctx.inline is not None:
            for record in records:
                try:
                    self.ctx.inline.add(record)
                except Exception as exc:
                    log.warning("inline drift evaluation failed: %s", exc)

    def feedback(self, items: list[dict[str, Any]]) -> Any:
        self.flush()  # predictions must be logged before their labels can be matched
        return record_feedback(self.ctx, items)


def _run(ctx, job_id: str, body: SimulateRequest) -> None:  # type: ignore[no-untyped-def]
    client = InProcessClient(ctx)
    try:
        res = run_batch(client, mode=body.mode, n=body.n,
                        mean_shift=body.mean_shift, var_scale=body.var_scale, seed=body.seed)
        client.flush()
        if ctx.inline is not None:
            ctx.inline.check_pending_now()  # labels just landed: parked drift windows can retrain now
        acc = f"{res.accuracy:.1%}" if res.accuracy is not None else "n/a"
        ctx.bus.publish("STREAM", "simulation_finished",
                        f"Streamed {res.sent} {body.mode} samples — live accuracy on batch {acc}",
                        {"job_id": job_id, **res.to_dict()})
    except Exception as exc:
        log.exception("simulation %s failed", job_id)
        ctx.bus.publish("STREAM", "simulation_failed", f"Simulation failed: {exc}", {"job_id": job_id})


@router.post("/simulate/batch", status_code=202, dependencies=[Depends(require_admin)])
def simulate(body: SimulateRequest, request: Request, background: BackgroundTasks) -> dict:
    ctx = request.app.state.ctx
    if body.n > ctx.settings.max_simulate_n:
        raise HTTPException(400, f"n={body.n} exceeds the limit of {ctx.settings.max_simulate_n} for this deployment")
    params = resolve_params(body.mode, body.mean_shift, body.var_scale)
    job_id = uuid.uuid4().hex[:12]
    concept = " + concept drift f₂" if params["regime"] == "f2" else ""
    ctx.bus.publish("STREAM", "simulation_started",
                    f"Injecting {body.n} {body.mode} samples (μ{params['mean_shift']:+.1f}σ, "
                    f"σ×{params['var_scale']:.1f}{concept})",
                    {"job_id": job_id, "mode": body.mode, "n": body.n, **params})
    if ctx.sync_telemetry:
        _run(ctx, job_id, body)  # Lambda freezes after the response: finish the batch first
    else:
        background.add_task(_run, ctx, job_id, body)
    return {"job_id": job_id, "mode": body.mode, "n": body.n, **params}
