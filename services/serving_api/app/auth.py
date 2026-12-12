"""Admin-key guard for control endpoints (/internal/*, /simulate/batch)."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request

HEADER = "X-DriftGuard-Key"


def require_admin(request: Request, x_driftguard_key: str | None = Header(default=None)) -> None:
    """No-op when ``settings.admin_key`` is empty (local default); otherwise constant-time check."""
    expected = request.app.state.ctx.settings.admin_key
    if expected and not hmac.compare_digest((x_driftguard_key or "").encode(), expected.encode()):
        raise HTTPException(401, "admin key required", headers={"WWW-Authenticate": "DriftGuard-Key"})
