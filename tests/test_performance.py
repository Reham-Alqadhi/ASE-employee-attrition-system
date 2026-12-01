"""Performance and stress tests of the use cases that read many records.

The load is raised in steps, as in the performance testing of the course, and the time
of each step is asserted against a generous limit so the test stays stable on a slow
machine. The measured times are printed with the option -s.
"""

import time

import pytest

LIMIT_SECONDS = 5.0


def _fill(service, hr_user, valid_record, count):
    for i in range(count):
        employee = service.add_employee(hr_user, {
            **valid_record, "employee_no": f"P-{i:05d}", "department": f"Dept {i % 8}",
            "job_role": f"Role {i % 12}", "age": 22 + i % 40, "overtime": i % 3 == 0,
            "job_satisfaction": 1 + i % 4})
        service.assess(hr_user, employee.id)


@pytest.mark.parametrize("count", [100, 500, 1000])
def test_the_overview_the_insights_and_the_export_scale_with_the_workforce(
        service, hr_user, valid_record, count):
    _fill(service, hr_user, valid_record, count)
    for name, action in (
        ("overview", lambda: service.overview(hr_user)),
        ("insights", lambda: service.group_insight(hr_user, "department")),
        ("export", lambda: service.export_risk_report(hr_user)),
    ):
        started = time.perf_counter()
        action()
        elapsed = time.perf_counter() - started
        print(f"{count} employees, {name}: {elapsed:.3f} s")
        assert elapsed < LIMIT_SECONDS


def test_stress_one_employee_assessed_many_times_keeps_every_result(service, hr_user,
                                                                   valid_record):
    employee = service.add_employee(hr_user, valid_record)
    started = time.perf_counter()
    for _ in range(300):
        service.assess(hr_user, employee.id)
    elapsed = time.perf_counter() - started
    print(f"300 assessments of one employee: {elapsed:.3f} s")
    assert len(service.history(hr_user, employee.id)) == 300
    assert elapsed < LIMIT_SECONDS * 2
