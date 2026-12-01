"""The sentence shown under a risk result.

The wording is part of what the system promises an HR user ("show the main factors
related to each prediction"), so it is tested like any other rule.
"""

from attrition.explanation import explain
from attrition.models import Factor

UP = Factor(name="Overtime", direction="increases", weight=1.1)
UP2 = Factor(name="Distance from home", direction="increases", weight=0.4)
DOWN = Factor(name="Years at company", direction="decreases", weight=0.6)
DOWN2 = Factor(name="Monthly income", direction="decreases", weight=0.3)


def test_it_names_both_sides_when_the_result_is_pulled_two_ways():
    sentence = explain([UP, DOWN], "High")
    assert sentence == ("Overtime is raising this result, while years at company "
                        "is holding it down.")


def test_it_says_nothing_is_offsetting_when_every_factor_raises_the_risk():
    assert explain([UP, UP2], "High") == (
        "Overtime and distance from home are raising this result, "
        "and nothing is offsetting it."
    )


def test_a_single_rising_factor_uses_the_singular_verb():
    assert explain([UP], "Medium").startswith("Overtime is raising")


def test_it_reads_a_low_result_as_protection_rather_than_risk():
    assert explain([DOWN, DOWN2], "Low") == (
        "Years at company and monthly income are keeping this result low; "
        "no factor is pushing it up."
    )


def test_a_single_protective_factor_uses_the_singular_verb():
    assert explain([DOWN], "Low").startswith("Years at company is keeping")


def test_it_does_not_invent_an_explanation_when_the_model_reports_no_factor():
    assert explain([], "Low") == (
        "The model reported no factor strong enough to explain this result."
    )
