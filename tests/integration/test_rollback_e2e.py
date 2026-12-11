"""Path C: one-click rollback survives a Serving API restart."""

import pytest

from tests.helpers import payload
from tests.integration.conftest import compose, promote_v2, wait_healthy

pytestmark = pytest.mark.integration


def test_rollback_persists_across_restart(fresh_stack):
    api = fresh_stack
    promote_v2(api)
    assert api.post("/predict", json=payload()).json()["model_version"] == "v2"
    assert api.post("/internal/rollback", json={"version": "v1"}).status_code == 200
    assert api.post("/predict", json=payload()).json()["model_version"] == "v1"
    compose("restart", "serving-api")
    wait_healthy()
    assert api.post("/predict", json=payload()).json()["model_version"] == "v1"
    models = {m["version"]: m["status"] for m in api.get("/models").json()["models"]}
    assert models["v1"] == "Active"
