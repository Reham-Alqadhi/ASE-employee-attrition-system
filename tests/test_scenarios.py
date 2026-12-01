"""Scenario and use-case tests that follow a whole user goal from start to end.

Each test names the use case of the specification it exercises (UC-01 to UC-04).
"""

import pytest

from attrition.errors import AccessDenied


def test_uc01_hr_prepares_the_data_and_reviews_the_workforce(service, hr_user, valid_record):
    """HR adds employees, assesses them and reads the overview and the department insight."""
    for i, dept in enumerate(["Sales", "Sales", "R&D"]):
        employee = service.add_employee(hr_user, {**valid_record, "employee_no": f"S-{i}",
                                                  "department": dept,
                                                  "overtime": i == 0, "job_satisfaction": 1 + i})
        service.assess(hr_user, employee.id)
    overview = service.overview(hr_user)
    assert sum(overview["counts"].values()) == 3
    assert {g["group"] for g in service.group_insight(hr_user, "department")} == {"Sales", "R&D"}


def test_uc02_hr_acts_on_a_high_risk_employee(service, hr_user, valid_record):
    """Assess, read the factors and suggestions, record the action, then assess again."""
    employee = service.add_employee(hr_user, {**valid_record, "overtime": True,
                                              "job_satisfaction": 1, "monthly_income": 1500,
                                              "years_at_company": 1})
    first = service.assess(hr_user, employee.id)
    assert first.factors
    service.record_follow_up(hr_user, employee.id, "Reduced overtime for two months.")
    service.update_employee(hr_user, employee.id, {**valid_record, "overtime": False,
                                                   "job_satisfaction": 4})
    second = service.assess(hr_user, employee.id)
    assert second.probability <= first.probability
    assert len(service.history(hr_user, employee.id)) == 2


def test_uc03_a_department_manager_sees_only_the_own_department(service, hr_user, sales_manager,
                                                               valid_record):
    own = service.add_employee(hr_user, valid_record)
    other = service.add_employee(hr_user, {**valid_record, "employee_no": "E-9100",
                                           "department": "R&D"})
    service.assess(hr_user, own.id)
    assert [e.id for e in service.list_employees(sales_manager)] == [own.id]
    with pytest.raises(AccessDenied):
        service.get_employee(sales_manager, other.id)
    assert service.overview(sales_manager)["total"] == 1


def test_uc04_hr_creates_a_manager_account_that_can_then_sign_in(service, hr_user, valid_record):
    service.add_employee(hr_user, {**valid_record, "department": "R&D"})
    secret = "a-long-password"  # noqa: S105 - a test value, not a credential
    service.create_manager_account(hr_user, "rd.manager", secret, secret, "R&D")
    manager = service.authenticate("rd.manager", secret)
    assert len(service.list_employees(manager)) == 1
