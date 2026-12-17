from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from driftguard import keys, streams
from driftguard.schemas import FeedbackRequest, PredictRequest, PredictResponse
from services.serving_api.app.inference import ModelUnavailableError, log_record, predict_core

router = APIRouter()
log = logging.getLogger("driftguard.api")


@router.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest, request: Request, background: BackgroundTasks) -> PredictResponse:
    ctx = request.app.state.ctx
    ctx.maybe_sync_pointer()
    try:
        resp, record = predict_core(ctx, req)
    except ModelUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    if ctx.sync_telemetry:
        log_record(ctx, record)  # Lambda may freeze before a BackgroundTask runs
    else:
        background.add_task(log_record, ctx, record)
    return resp


def record_feedback(ctx, items: list[dict]) -> dict:  # type: ignore[no-untyped-def]
    streams.log_labels(ctx.redis, items, ttl=ctx.settings.label_ttl_seconds)
    preds = streams.fetch_predictions(ctx.redis, [i["request_id"] for i in items])
    pairs = [f"{preds[i['request_id']]},{i['label']}" for i in items if i["request_id"] in preds]
    if pairs:
        ctx.redis.lpush(keys.FEEDBACK_RECENT, *pairs)
        ctx.redis.ltrim(keys.FEEDBACK_RECENT, 0, 499)
    return {"accepted": len(items), "matched": len(pairs)}


@router.post("/feedback")
def feedback(body: FeedbackRequest, request: Request) -> dict:
    ctx = request.app.state.ctx
    try:
        result = record_feedback(ctx, [i.model_dump() for i in body.items])
    except Exception as exc:
        raise HTTPException(503, f"label store unavailable: {exc}") from exc
    if ctx.inline is not None:  # serverless: delayed labels may unblock a parked drift window
        try:
            ctx.inline.check_pending_now()
        except Exception as exc:
            log.warning("parked-window check failed: %s", exc)
    return result
