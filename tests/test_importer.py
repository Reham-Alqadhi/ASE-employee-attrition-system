"""Tests for bulk import (story S2)."""

import csv

from attrition.importer import check_columns, import_rows, read_rows


def test_valid_rows_are_accepted(valid_record):
    report = import_rows([valid_record])
    assert report.accepted_count == 1 and report.rejected_count == 0


def test_invalid_row_is_rejected_with_its_row_number(valid_record):
    bad = {**valid_record, "employee_no": "E-9002", "age": 5}
    report = import_rows([valid_record, bad])
    assert report.accepted_count == 1
    assert report.rejected[0][0] == 3          # header is row 1
    assert "age" in report.rejected[0][1]


def test_duplicate_employee_number_in_the_file_is_rejected(valid_record):
    report = import_rows([valid_record, dict(valid_record)])
    assert report.accepted_count == 1 and report.rejected_count == 1
    assert "duplicate" in report.rejected[0][1]


def test_employee_already_in_the_system_is_rejected(valid_record):
    report = import_rows([valid_record], seen={valid_record["employee_no"]})
    assert report.accepted_count == 0 and report.rejected_count == 1


def test_missing_columns_are_detected(valid_record):
    incomplete = {k: v for k, v in valid_record.items() if k != "overtime"}
    assert check_columns([incomplete]) == ["overtime"]


def test_csv_file_is_read(tmp_path, valid_record):
    path = tmp_path / "employees.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(valid_record))
        writer.writeheader()
        writer.writerow(valid_record)
    rows = read_rows(path)
    assert len(rows) == 1 and rows[0]["employee_no"] == "E-9001"


def test_summary_reports_both_counts(valid_record):
    report = import_rows([valid_record, {**valid_record, "employee_no": "E-9003", "age": 3}])
    assert report.summary() == "1 record(s) accepted, 1 rejected"
