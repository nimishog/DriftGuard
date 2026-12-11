"""Traffic & Drift Simulator."""

import json

import httpx
import numpy as np
import pytest
import respx

from driftguard import oracle
from driftguard.schemas import PredictRequest
from services.simulator.simulator import HttpSimClient, resolve_params, run_batch

pytestmark = pytest.mark.unit


class FakeClient:
    def __init__(self, fail_every: int = 0):
        self.payloads, self.feedback_calls, self.fail_every = [], [], fail_every

    def predict(self, payload):
        self.payloads.append(payload)
        if self.fail_every and len(self.payloads) % self.fail_every == 0:
            raise httpx.ConnectError("boom")
        return {"prediction": 1, "probability": 0.9, "model_version": "v1", "request_id": payload["request_id"]}

    def feedback(self, items):
        self.feedback_calls.append(items)


def test_resolve_params():
    assert resolve_params("normal") == {"mean_shift": 0.0, "var_scale": 1.0, "regime": "f1"}
    assert resolve_params("severe")["regime"] == "f2"
    assert resolve_params("moderate", mean_shift=2.0) == {"mean_shift": 2.0, "var_scale": 1.2, "regime": "f1"}
    with pytest.raises(ValueError):
        resolve_params("bogus")


def test_run_batch_sends_predictions_then_delayed_labels():
    c = FakeClient()
    res = run_batch(c, mode="normal", n=50, seed=1)
    assert res.sent == 50 and res.errors == 0
    assert len({p["request_id"] for p in c.payloads}) == 50
    for p in c.payloads:
        PredictRequest.model_validate(p)
    [items] = c.feedback_calls
    assert [i["request_id"] for i in items] == [p["request_id"] for p in c.payloads]
    expected = oracle.generate(50, seed=1)["label"].tolist()
    assert [i["label"] for i in items] == expected
    assert res.accuracy == pytest.approx(np.mean(np.array(expected) == 1))


def test_severe_mode_shifts_payloads():
    c = FakeClient()
    run_batch(c, mode="severe", n=300, seed=2)
    mu, sd = oracle.BASE_PARAMS["amount"]
    assert np.mean([p["amount"] for p in c.payloads]) > mu + sd


def test_errors_are_counted_and_excluded_from_feedback():
    c = FakeClient(fail_every=5)
    res = run_batch(c, n=20, seed=3)
    assert res.errors == 4 and res.sent == 16
    assert len(c.feedback_calls[0]) == 16


@respx.mock
def test_http_client_targets_serving_api():
    p = respx.post("http://serving-api:8000/predict").mock(
        return_value=httpx.Response(200, json={"prediction": 0, "probability": 0.1, "model_version": "v1", "request_id": "a", "latency_ms": 1})
    )
    f = respx.post("http://serving-api:8000/feedback").mock(return_value=httpx.Response(200, json={"accepted": 1}))
    c = HttpSimClient("http://serving-api:8000", http=httpx.Client())
    assert c.predict({"request_id": "a"})["prediction"] == 0
    c.feedback([{"request_id": "a", "label": 1}])
    assert p.called and json.loads(f.calls.last.request.read()) == {"items": [{"request_id": "a", "label": 1}]}
