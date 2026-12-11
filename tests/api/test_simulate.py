"""POST /simulate/batch — UI-triggered traffic & drift injection."""

import pytest

from driftguard import keys

pytestmark = pytest.mark.api


def test_severe_batch_streams_shifted_traffic_with_labels(client, redis):
    r = client.post("/simulate/batch", json={"mode": "severe", "n": 50, "seed": 1})
    assert r.status_code == 202
    body = r.json()
    assert body["job_id"] and body["n"] == 50
    assert (body["mean_shift"], body["var_scale"], body["regime"]) == (1.5, 1.5, "f2")
    # background task has completed when TestClient returns
    assert redis.xlen(keys.FEATURE_STREAM) == 50
    assert redis.xlen(keys.LABEL_STREAM) == 50


def test_slider_overrides(client):
    body = client.post("/simulate/batch", json={"mode": "moderate", "n": 5, "mean_shift": 2.5, "var_scale": 0.5}).json()
    assert (body["mean_shift"], body["var_scale"]) == (2.5, 0.5)


@pytest.mark.parametrize("bad", [{"mode": "chaos"}, {"n": 0}, {"var_scale": 0}])
def test_invalid_simulation_is_422(client, bad):
    assert client.post("/simulate/batch", json=bad).status_code == 422
