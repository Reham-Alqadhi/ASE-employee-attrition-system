"""Unit tests for the retention rule set (story S8)."""

from attrition.models import Factor
from attrition.recommendations import MAX_SUGGESTIONS, RULES, recommend


def test_only_risk_increasing_factors_produce_suggestions():
    factors = [Factor("Overtime", "increases", 1.0), Factor("Monthly income", "decreases", 0.9)]
    assert recommend(factors, "High") == [RULES["Overtime"]]


def test_suggestions_follow_the_strongest_factor_first():
    factors = [Factor("Distance from home", "increases", 0.3),
               Factor("Overtime", "increases", 1.2)]
    assert recommend(factors, "High")[0] == RULES["Overtime"]


def test_low_risk_employees_get_no_suggestions():
    assert recommend([Factor("Overtime", "increases", 1.0)], "Low") == []


def test_number_of_suggestions_is_capped():
    factors = [Factor(name, "increases", 1.0) for name in RULES]
    assert len(recommend(factors, "High")) == MAX_SUGGESTIONS


def test_unknown_factor_is_ignored_rather_than_invented():
    assert recommend([Factor("Unknown factor", "increases", 2.0)], "High") == []
