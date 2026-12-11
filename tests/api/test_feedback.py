"""POST /feedback — delayed ground truth + live accuracy."""

import pytest

from driftguard import keys
from tests.helpers import payload

pytestmark = pytest.mark.api


def predict_n(client, n):
    return [client.post("/predict", json=payload(amount=50.0 + 10 * i)).json() for i in range(n)]


def test_labels_are_recorded(client, redis):
    preds = predict_n(client, 3)
    items = [{"request_id": p["request_id"], "label": p["prediction"]} for p in preds]
    r = client.post("/feedback", json={"items": items})
    assert r.status_code == 200 and r.json()["accepted"] == 3
    assert redis.xlen(keys.LABEL_STREAM) == 3
    assert redis.get(keys.label_key(preds[0]["request_id"])) == str(preds[0]["prediction"])


def test_live_accuracy_reflects_feedback(client):
    preds = predict_n(client, 4)
    client.post("/feedback", json={"items": [{"request_id": p["request_id"], "label": p["prediction"]} for p in preds]})
    assert client.get("/health/status").json()["live_metrics"]["accuracy"] == 1.0
    client.post("/feedback", json={"items": [{"request_id": p["request_id"], "label": 1 - p["prediction"]} for p in preds]})
    live = client.get("/health/status").json()["live_metrics"]
    assert live["accuracy"] == 0.5 and live["n"] == 8


def test_unknown_request_ids_do_not_skew_metrics(client):
    client.post("/feedback", json={"items": [{"request_id": "ghost", "label": 1}]})
    assert client.get("/health/status").json()["live_metrics"]["n"] == 0


@pytest.mark.parametrize("body", [{"items": []}, {"items": [{"request_id": "a", "label": 3}]}, {}])
def test_invalid_feedback_is_422(client, body):
    assert client.post("/feedback", json=body).status_code == 422
