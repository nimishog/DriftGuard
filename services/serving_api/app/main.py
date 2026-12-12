"""Serving API (Hot Path) — FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from driftguard.adapters.storage import StorageAdapter, build_storages
from driftguard.config import Settings
from driftguard.pipeline import WindowProcessor
from driftguard.redis_guard import GuardedRedis
from services.serving_api.app.cloud import InlineDriftEvaluator, PointerPoller
from services.serving_api.app.context import AppContext
from services.serving_api.app.routes import events, internal, observability, predict, simulate

log = logging.getLogger("driftguard.api")


def create_app(
    settings: Settings | None = None,
    *,
    redis: Any = None,
    model_storage: StorageAdapter | None = None,
    data_storage: StorageAdapter | None = None,
    trigger: Any = None,
) -> FastAPI:
    """Build the app. Dependencies are injectable so tests can pass fakeredis + tmp storage.

    In cloud mode the app also exposes ``app.state.sync_pointer()`` (poll the Redis live
    pointer and hot-swap if it changed) and evaluates drift inline every
    ``settings.inline_eval_every`` predictions, firing ``trigger`` on breach.
    """
    settings = settings or Settings.from_env()
    if redis is None:
        import redis as redis_lib

        redis = redis_lib.Redis.from_url(
            settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=2,
            health_check_interval=30,
        )
    if model_storage is None or data_storage is None:
        d, m = build_storages(settings)
        data_storage = data_storage or d
        model_storage = model_storage or m

    redis = GuardedRedis(redis)
    ctx = AppContext(settings, redis, data_storage, model_storage, trigger=trigger)
    poller: PointerPoller | None = None

    def sync_pointer() -> None:
        ptr = ctx.read_pointer()
        if ptr and ptr.version != ctx.hotswap.version and ctx.registry.artifact_exists(ptr.version):
            res = ctx.swap_to(ptr.version, ptr.source)
            ctx.bus.publish("SERVE", "model_reloaded",
                            f"Pointer sync: {res.previous_version} → {res.version}",
                            {"version": res.version, "previous_version": res.previous_version})

    if settings.mode in ("cloud", "lambda"):
        if ctx.trigger is None:
            from driftguard.adapters.trigger import build_trigger

            ctx.trigger = build_trigger(settings)
        ctx.inline = InlineDriftEvaluator(
            WindowProcessor(settings, redis=redis, data_storage=data_storage,
                            model_storage=model_storage, trigger=ctx.trigger, bus=ctx.bus),
            every=settings.inline_eval_every,
        )
    if settings.mode == "lambda":
        # Lambda freezes the sandbox after each response: no background work, no poller thread
        ctx.sync_telemetry = True
        ctx.pointer_sync = sync_pointer

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal poller
        version = ctx.resolve_active_version()
        if version:
            try:
                ctx.swap_to(version, "reload")
                log.info("serving %s", version)
            except Exception as exc:
                log.error("failed to load %s at startup: %s", version, exc)
                fallback = ctx.registry.get_active()
                if fallback and fallback.active_version != version:
                    ctx.swap_to(fallback.active_version, "reload")
        else:
            log.warning("registry is empty — /predict returns 503 until a model is promoted")
        if settings.mode == "cloud":
            poller = PointerPoller(sync_pointer, settings.cloud_poll_seconds)
            poller.start()
        yield
        if poller:
            poller.stop()

    app = FastAPI(title="DriftGuard Serving API", version="0.1.0", lifespan=lifespan)
    app.state.ctx = ctx
    app.state.sync_pointer = sync_pointer
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (predict.router, internal.router, observability.router, events.router, simulate.router):
        app.include_router(r)
    return app
