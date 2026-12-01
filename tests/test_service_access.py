"""Integration tests for the use cases and the access rules (stories S1, S3, S7)."""

import pytest

from attrition.errors import AccessDenied, NotFound, ValidationError


def test_hr_can_add_and_read_an_employee(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    assert employee.id is not None
    assert service.get_employee(hr_user, employee.id).full_name == "Test Employee"


def test_manager_cannot_add_employees(service, hr_user, sales_manager, valid_record):
    with pytest.raises(AccessDenied):
        service.add_employee(sales_manager, valid_record)


def test_manager_sees_only_their_own_department(service, hr_user, sales_manager, valid_record):
    service.add_employee(hr_user, valid_record)
    service.add_employee(hr_user, {**valid_record, "employee_no": "E-9100",
                                   "full_name": "Other", "department": "R&D"})
    visible = service.list_employees(sales_manager)
    assert [e.department for e in visible] == ["Sales"]
    assert len(service.list_employees(hr_user)) == 2


def test_manager_is_refused_an_employee_outside_the_department(service, hr_user,
                                                               sales_manager, valid_record):
    other = service.add_employee(hr_user, {**valid_record, "employee_no": "E-9101",
                                           "department": "R&D"})
    with pytest.raises(AccessDenied):
        service.get_employee(sales_manager, other.id)


def test_invalid_employee_is_refused_before_it_reaches_the_database(service, hr_user,
                                                                    valid_record, conn):
    with pytest.raises(ValidationError):
        service.add_employee(hr_user, {**valid_record, "job_satisfaction": 9})
    assert conn.execute("SELECT COUNT(*) AS n FROM employees").fetchone()["n"] == 0


def test_update_changes_the_stored_record(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    updated = service.update_employee(hr_user, employee.id,
                                      {**valid_record, "monthly_income": 8000})
    assert updated.monthly_income == 8000


def test_unknown_employee_raises_not_found(service, hr_user):
    with pytest.raises(NotFound):
        service.get_employee(hr_user, 999)


def test_authentication_accepts_and_rejects_correctly(service, hr_user):
    assert service.authenticate("hr", "hr-password").role == "hr_staff"
    assert service.authenticate("hr", "wrong") is None
    assert service.authenticate("ghost", "hr-password") is None
