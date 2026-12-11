"""Model pipeline + compiled hot-path scorer."""

import numpy as np
import pytest

from driftguard import oracle
from driftguard.modeling import FastLinearScorer, compile_scorer, dumps, loads, to_frame, train_model
from driftguard.schemas import FEATURE_COLUMNS
from tests.helpers import TaggedModel

pytestmark = pytest.mark.unit


def test_fast_scorer_matches_pipeline_probabilities():
    model = train_model(oracle.generate(1500, seed=1))
    rows = oracle.generate_mode(300, "severe", seed=2)[list(FEATURE_COLUMNS)].to_dict("records")
    expected = model.predict_proba(to_frame(rows))[:, 1]
    scorer = compile_scorer(model)
    assert isinstance(scorer, FastLinearScorer)
    np.testing.assert_allclose([scorer(r) for r in rows], expected, atol=1e-9)


def test_unknown_models_fall_back_to_predict_proba():
    scorer = compile_scorer(TaggedModel("x", p=0.7))
    assert scorer(dict(amount=1, tenure=1, velocity=1, balance=1, channel="web", hour=1)) == pytest.approx(0.7)


def test_serialisation_roundtrip():
    model = train_model(oracle.generate(300, seed=3))
    X = to_frame(oracle.generate(20, seed=4))
    np.testing.assert_allclose(loads(dumps(model)).predict_proba(X), model.predict_proba(X))
