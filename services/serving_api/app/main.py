"""Serving API (Hot Path) — FastAPI application factory."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from driftguard.adapters.storage import StorageAdapter
from driftguard.config import Settings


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
    raise NotImplementedError


app: FastAPI | None = None  # created lazily by ``services.serving_api.app.asgi``
