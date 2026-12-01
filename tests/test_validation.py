"""Unit tests for the validation rules (story S5)."""

import pytest

from attrition.errors import ValidationError
from attrition.validation import is_valid, validate


def test_valid_record_is_normalised(valid_record):
    clean = validate(valid_record)
    assert clean["age"] == 30
    assert clean["monthly_income"] == 5000.0
    assert clean["overtime"] is False


def test_text_booleans_are_accepted(valid_record):
    valid_record["overtime"] = "Yes"
    assert validate(valid_record)["overtime"] is True
    valid_record["overtime"] = "no"
    assert validate(valid_record)["overtime"] is False


def test_missing_required_field_is_reported(valid_record):
    del valid_record["department"]
    with pytest.raises(ValidationError) as exc:
        validate(valid_record)
    assert "department" in exc.value.errors


def test_every_invalid_field_is_reported_at_once(valid_record):
    valid_record.update(age=12, job_satisfaction=9, monthly_income=-5)
    with pytest.raises(ValidationError) as exc:
        validate(valid_record)
    assert set(exc.value.errors) == {"age", "job_satisfaction", "monthly_income"}


def test_tenure_must_be_consistent_with_age(valid_record):
    valid_record.update(age=25, years_at_company=20)
    with pytest.raises(ValidationError) as exc:
        validate(valid_record)
    assert "years_at_company" in exc.value.errors


def test_unparsable_overtime_is_rejected(valid_record):
    valid_record["overtime"] = "maybe"
    assert is_valid(valid_record) is False
