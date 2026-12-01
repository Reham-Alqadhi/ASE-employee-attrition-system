"""Tests for the model adapter (stories S4 and S6).

These verify the INTERFACE to the model, not the quality of the model itself: training
and evaluating the model is outside the scope of this project.
"""

import json

from attrition.predictor import FileModel, StubModel, band_for, load_model


def test_probability_is_a_valid_probability(valid_record):
    probability, _ = StubModel().predict(valid_record)
    assert 0.0 <= probability <= 1.0


def test_factors_are_returned_and_ordered(valid_record):
    _, factors = StubModel().predict(valid_record)
    assert factors, "the model must report the factors behind the result"
    assert len(factors) <= 5
    weights = [f.weight for f in factors]
    assert weights == sorted(weights, reverse=True)
    assert all(f.direction in {"increases", "decreases"} for f in factors)


def test_overtime_raises_the_risk(valid_record):
    without, _ = StubModel().predict({**valid_record, "overtime": False})
    with_overtime, _ = StubModel().predict({**valid_record, "overtime": True})
    assert with_overtime > without


def test_bands_follow_the_configured_thresholds():
    assert band_for(0.95) == "High"
    assert band_for(0.45) == "Medium"
    assert band_for(0.05) == "Low"


def test_prediction_is_deterministic(valid_record):
    model = StubModel()
    assert model.predict(valid_record)[0] == model.predict(valid_record)[0]


def test_trained_artifact_is_used_when_present(tmp_path, valid_record):
    artifact = tmp_path / "model.json"
    artifact.write_text(json.dumps({
        "version": "hr-attrition-2.3",
        "intercept": 0.0,
        "weights": {"age": 0.1, "monthly_income": -0.2, "years_at_company": -0.1,
                     "job_satisfaction": -0.3, "overtime": 0.9, "distance_from_home": 0.2},
    }), encoding="utf-8")
    model = load_model(artifact)
    assert isinstance(model, FileModel)
    assert model.version == "hr-attrition-2.3"
    probability, factors = model.predict(valid_record)
    assert 0.0 <= probability <= 1.0 and factors


def test_stub_is_used_when_the_artifact_is_absent(tmp_path):
    assert isinstance(load_model(tmp_path / "missing.json"), StubModel)
