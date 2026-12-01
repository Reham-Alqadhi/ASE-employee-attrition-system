"""Integration tests for the end-to-end assessment flow (stories S4, S6, S9, S10, S11, S12)."""

import pytest

from attrition.errors import AccessDenied, ValidationError


def test_assessment_is_stored_with_its_band_and_model_version(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    assessment = service.assess(hr_user, employee.id)
    assert assessment.id is not None
    assert assessment.band in {"Low", "Medium", "High"}
    assert assessment.model_version == "stub-1.0"
    assert assessment.factors


def test_history_keeps_every_assessment(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    service.assess(hr_user, employee.id)
    service.assess(hr_user, employee.id)
    assert len(service.history(hr_user, employee.id)) == 2


def test_manager_cannot_assess_another_department(service, hr_user, sales_manager, valid_record):
    other = service.add_employee(hr_user, {**valid_record, "employee_no": "E-9200",
                                           "department": "R&D"})
    with pytest.raises(AccessDenied):
        service.assess(sales_manager, other.id)


def test_overview_counts_every_employee(service, hr_user, valid_record):
    first = service.add_employee(hr_user, valid_record)
    service.add_employee(hr_user, {**valid_record, "employee_no": "E-9201",
                                   "department": "R&D"})
    service.assess(hr_user, first.id)
    overview = service.overview(hr_user)
    assert overview["total"] == 2
    assert overview["counts"]["Not assessed"] == 1
    assert sum(overview["counts"].values()) == 2


def test_overview_is_limited_to_the_manager_scope(service, hr_user, sales_manager, valid_record):
    service.add_employee(hr_user, valid_record)
    service.add_employee(hr_user, {**valid_record, "employee_no": "E-9202",
                                   "department": "R&D"})
    assert service.overview(sales_manager)["total"] == 1


def test_group_insight_aggregates_by_department(service, hr_user, valid_record):
    first = service.add_employee(hr_user, valid_record)
    second = service.add_employee(hr_user, {**valid_record, "employee_no": "E-9203",
                                            "department": "R&D", "overtime": True})
    service.assess(hr_user, first.id)
    service.assess(hr_user, second.id)
    groups = {g["group"]: g for g in service.group_insight(hr_user, "department")}
    assert set(groups) == {"Sales", "R&D"}
    assert groups["R&D"]["average_probability"] > groups["Sales"]["average_probability"]


def test_group_insight_rejects_an_unknown_dimension(service, hr_user):
    with pytest.raises(ValueError):
        service.group_insight(hr_user, "favourite_colour")


def test_recommendations_follow_the_assessment(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, {**valid_record, "overtime": True,
                                              "job_satisfaction": 1, "monthly_income": 3500})
    assessment = service.assess(hr_user, employee.id)
    suggestions = service.recommendations(assessment)
    assert suggestions and len(suggestions) <= 3


def test_follow_up_is_recorded_with_its_author(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    service.record_follow_up(hr_user, employee.id, "Reviewed workload with the line manager")
    recorded = service.follow_ups(hr_user, employee.id)
    assert len(recorded) == 1
    assert recorded[0]["author"] == "hr"


def test_empty_follow_up_is_refused(service, hr_user, valid_record):
    employee = service.add_employee(hr_user, valid_record)
    with pytest.raises(ValidationError):
        service.record_follow_up(hr_user, employee.id, "   ")


def test_import_file_loads_records_into_the_system(service, hr_user, valid_record, tmp_path):
    import csv
    path = tmp_path / "employees.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(valid_record))
        writer.writeheader()
        writer.writerow(valid_record)
        writer.writerow({**valid_record, "employee_no": "E-9301", "age": 2})
    report = service.import_file(hr_user, path)
    assert report.accepted_count == 1 and report.rejected_count == 1
    assert len(service.list_employees(hr_user)) == 1


def test_import_rejects_a_file_with_missing_columns(service, hr_user, valid_record, tmp_path):
    import csv
    fields = [f for f in valid_record if f != "overtime"]
    path = tmp_path / "bad.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({k: valid_record[k] for k in fields})
    with pytest.raises(ValidationError):
        service.import_file(hr_user, path)
