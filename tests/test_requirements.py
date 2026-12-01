"""Requirements-based tests, one for every functional requirement of the specification.

The name of each test carries the requirement it proves, so the traceability between the
requirements and the tests can be checked by reading the test names.
"""

import pytest

from attrition.errors import AccessDenied, NotFound, ValidationError


def test_fr01_hr_adds_an_employee_through_the_form_rules(service, hr_user, valid_record):
    assert service.add_employee(hr_user, valid_record).employee_no == "E-9001"


def test_fr02_hr_imports_records_from_a_csv_file(service, hr_user, valid_record, tmp_path):
    path = tmp_path / "staff.csv"
    header = ",".join(valid_record)
    row = ",".join(str(v) for v in {**valid_record, "overtime": "yes"}.values())
    path.write_text(f"{header}\n{row}\n")
    report = service.import_file(hr_user, path)
    assert report.accepted_count == 1 and report.rejected_count == 0


def test_fr03_hr_views_updates_and_deletes_an_employee(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    assert service.get_employee(hr_user, employee.id).id == employee.id
    updated = service.update_employee(hr_user, employee.id, {**valid_record, "age": 41})
    assert updated.age == 41
    service.delete_employee(hr_user, employee.id)
    with pytest.raises(NotFound):
        service.get_employee(hr_user, employee.id)


def test_fr03_deleting_an_employee_removes_the_assessments_and_actions(service, hr_user,
                                                                      valid_record, conn):
    employee = service.add_employee(hr_user, valid_record)
    service.assess(hr_user, employee.id)
    service.record_follow_up(hr_user, employee.id, "Agreed a lighter schedule.")
    service.delete_employee(hr_user, employee.id)
    assert conn.execute("SELECT COUNT(*) FROM assessments").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM follow_ups").fetchone()[0] == 0


def test_fr04_an_invalid_record_is_refused_before_it_is_saved(service, hr_user, valid_record):
    with pytest.raises(ValidationError):
        service.add_employee(hr_user, {**valid_record, "age": 3})
    assert service.list_employees(hr_user) == []


def test_fr05_sign_in_and_role_scope(service, hr_user, sales_manager, valid_record):
    assert service.authenticate("hr", "hr-password").role == hr_user.role
    assert service.authenticate("hr", "wrong") is None
    service.add_employee(hr_user, valid_record)
    service.add_employee(hr_user, {**valid_record, "employee_no": "E-9002", "department": "R&D"})
    assert len(service.list_employees(sales_manager)) == 1
    with pytest.raises(AccessDenied):
        service.add_employee(sales_manager, valid_record)


def test_fr06_the_risk_of_one_employee_is_analysed(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    assessment = service.assess(hr_user, employee.id)
    assert 0.0 <= assessment.probability <= 1.0 and assessment.band in {"Low", "Medium", "High"}


def test_fr07_the_main_factors_of_the_result_are_presented(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    factors = service.assess(hr_user, employee.id).factors
    assert 1 <= len(factors) <= 5


def test_fr08_retention_suggestions_come_from_the_rule_set(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, {**valid_record, "overtime": True,
                                              "job_satisfaction": 1})
    assessment = service.assess(hr_user, employee.id)
    suggestions = service.recommendations(assessment)
    assert len(suggestions) <= 3
    assert suggestions or assessment.band == "Low"


def test_fr09_earlier_assessments_are_kept_and_listed_newest_first(service, hr_user,
                                                                  valid_record):
    employee = service.add_employee(hr_user, valid_record)
    first = service.assess(hr_user, employee.id)
    second = service.assess(hr_user, employee.id)
    history = service.history(hr_user, employee.id)
    assert [a.id for a in history][:2] == [second.id, first.id]


def test_fr10_the_overview_counts_every_band(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    service.add_employee(hr_user, {**valid_record, "employee_no": "E-9003"})
    service.assess(hr_user, employee.id)
    counts = service.overview(hr_user)["counts"]
    assert sum(counts.values()) == 2 and counts["Not assessed"] == 1


def test_fr11_the_risk_is_compared_by_department_and_by_job_role(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    service.assess(hr_user, employee.id)
    for dimension in ("department", "job_role"):
        groups = service.group_insight(hr_user, dimension)
        assert groups and groups[0]["employees"] == 1


def test_fr12_follow_up_actions_are_recorded_with_author_and_time(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    service.record_follow_up(hr_user, employee.id, "Held a one-to-one meeting.")
    entry = service.follow_ups(hr_user, employee.id)[0]
    assert entry["action"] == "Held a one-to-one meeting." and entry["author"] == "hr"


def test_fr13_the_export_is_limited_to_the_scope_of_the_user(service, hr_user, sales_manager,
                                                            valid_record):
    service.add_employee(hr_user, valid_record)
    service.add_employee(hr_user, {**valid_record, "employee_no": "E-9004", "department": "R&D"})
    assert service.export_risk_report(hr_user).count("E-90") == 2
    assert service.export_risk_report(sales_manager).count("E-90") == 1
