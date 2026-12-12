from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

router = APIRouter()
BACKFILL = 50
HEARTBEAT_S = 15.0


def _fmt(entry_id: str, ev) -> str:  # type: ignore[no-untyped-def]
    return f"id: {entry_id}\nevent: pipeline\ndata: {ev.model_dump_json()}\n\n"


@router.get("/events/stream")
async def events_stream(
    request: Request,
    last_id: str | None = Query(None, description="resume after this stream id (Last-Event-ID)"),
    limit: int | None = Query(None, ge=1, le=10_000),
    timeout: float | None = Query(None, gt=0, le=3600, description="end after this many idle seconds"),
) -> StreamingResponse:
    ctx = request.app.state.ctx
    bus = ctx.bus
    cursor = last_id or request.headers.get("last-event-id")

    async def gen():
        nonlocal cursor
        sent = 0
        idle_since = time.monotonic()
        started = idle_since
        max_s = ctx.settings.sse_max_seconds
        last_beat = time.monotonic()
        yield "retry: 2000\n\n"
        try:
            if cursor is None:  # fresh connection: backfill recent history, then follow
                backlog = await run_in_threadpool(bus.recent_with_ids, BACKFILL)
                cursor = backlog[-1][0] if backlog else "0-0"
                for entry_id, ev in backlog:
                    yield _fmt(entry_id, ev)
                    sent += 1
                    if limit and sent >= limit:
                        return
        except Exception:
            cursor = cursor or "0-0"
        while True:
            if await request.is_disconnected():
                return
            try:
                items = await run_in_threadpool(bus.read, cursor, 100)
            except Exception:
                items = []
                await asyncio.sleep(1.0)
            for entry_id, ev in items:
                cursor = entry_id
                yield _fmt(entry_id, ev)
                sent += 1
                if limit and sent >= limit:
                    return
            now = time.monotonic()
            if max_s and now - started >= max_s:
                return  # EventSource reconnects and resumes from Last-Event-ID / last_id
            if items:
                idle_since = now
            elif timeout and now - idle_since >= timeout:
                return
            if now - last_beat >= HEARTBEAT_S:
                last_beat = now
                yield ": ping\n\n"
            if not items:
                await asyncio.sleep(ctx.settings.sse_poll_seconds)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
