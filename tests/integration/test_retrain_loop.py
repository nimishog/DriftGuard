"""Path B end-to-end: drift -> lock -> DooD trainer -> gate -> atomic promote -> hot-swap."""

import time

import numpy as np
import pytest

from driftguard import oracle
from tests.helpers import row_payload
from tests.integration.conftest import all_events, compose, simulate, wait_for_event

pytestmark = pytest.mark.integration


def test_full_automated_recovery(fresh_stack):
    api = fresh_stack
    t0 = time.time()

    # 1. clean traffic never triggers retraining
    simulate(api, "normal", 400, seed=1)
    time.sleep(6)
    assert not [e for e in all_events(api) if e["type"] == "drift_detected" and e["ts"] >= t0]

    # 2. severe drift -> full pipeline
    t1 = time.time()
    simulate(api, "severe", 400, seed=2)
    drift = wait_for_event(api, "drift_detected", after=t1, timeout=60)
    spawn = wait_for_event(api, "trainer_spawned", after=t1)
    gate = wait_for_event(api, "challenger_promoted", after=t1)
    swap = wait_for_event(api, "model_reloaded", after=t1)
    assert drift["ts"] <= spawn["ts"] <= gate["ts"] <= swap["ts"]

    # 3. hot path now serves v2
    assert api.post("/predict", json=row_payload(oracle.generate(1, seed=3).iloc[0])).json()["model_version"] == "v2"

    # 4. baseline refreshed to the drifted distribution
    out = compose("exec", "-T", "monitor", "python", "-c",
                  "import pandas as pd;print(pd.read_parquet('/app/data/reference.parquet').amount.mean())").stdout
    mu, sd = oracle.BASE_PARAMS["amount"]
    assert float(out.strip()) > mu + sd

    # 5. same drifted traffic no longer re-triggers (no infinite loop)
    t2 = time.time()
    simulate(api, "severe", 400, seed=4)
    time.sleep(12)
    assert not [e for e in all_events(api) if e["type"] == "trainer_spawned" and e["ts"] >= t2]

    # 6. accuracy on drifted traffic recovered
    test = oracle.generate_mode(300, "severe", seed=5)
    preds = [api.post("/predict", json=row_payload(r)).json()["prediction"] for _, r in test.iterrows()]
    assert np.mean(np.array(preds) == test["label"].to_numpy()) >= 0.85
