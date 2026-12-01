"""Partition and boundary tests for the validation rules (story S5).

Each numeric field is split into equivalence partitions, and the values on both sides
of every boundary are tested, as in the guideline-based testing of the course.
"""

import pytest

from attrition.errors import ValidationError
from attrition.validation import validate

# (field, value, accepted)
CASES = [
    ("age", 17, False), ("age", 18, True), ("age", 44, True), ("age", 70, True), ("age", 71, False),
    ("monthly_income", 0, False), ("monthly_income", 0.01, True), ("monthly_income", 5000, True),
    ("monthly_income", 10**9, True), ("monthly_income", -1, False),
    ("years_at_company", -1, False), ("years_at_company", 0, True), ("years_at_company", 13, True),
    ("years_at_company", 14, False),  # age 30 allows at most 30 - 17 = 13 years
    ("job_satisfaction", 0, False), ("job_satisfaction", 1, True), ("job_satisfaction", 4, True),
    ("job_satisfaction", 5, False),
    ("distance_from_home", -1, False), ("distance_from_home", 0, True),
    ("distance_from_home", 500, True),
]


@pytest.mark.parametrize("field,value,accepted", CASES)
def test_boundary_values(valid_record, field, value, accepted):
    record = {**valid_record, field: value}
    if field == "age":
        record["years_at_company"] = 0  # keep the age and tenure rule out of this test
    if accepted:
        assert validate(record)[field] == pytest.approx(value)
    else:
        with pytest.raises(ValidationError) as caught:
            validate(record)
        assert field in caught.value.errors


@pytest.mark.parametrize("text,expected", [
    ("yes", True), ("Y", True), ("TRUE", True), ("1", True),
    ("no", False), ("N", False), ("false", False), ("0", False),
])
def test_overtime_partitions_of_text_values(valid_record, text, expected):
    assert validate({**valid_record, "overtime": text})["overtime"] is expected


@pytest.mark.parametrize("bad", ["maybe", "2", "ja", "  "])
def test_overtime_values_outside_the_partitions_are_refused(valid_record, bad):
    with pytest.raises(ValidationError) as caught:
        validate({**valid_record, "overtime": bad})
    assert "overtime" in caught.value.errors


@pytest.mark.parametrize("field", ["age", "monthly_income", "years_at_company",
                                   "job_satisfaction", "distance_from_home"])
@pytest.mark.parametrize("bad", ["abc", "12abc", "1e", "--5"])
def test_non_numeric_text_is_refused(valid_record, field, bad):
    with pytest.raises(ValidationError) as caught:
        validate({**valid_record, field: bad})
    assert field in caught.value.errors


def test_numbers_with_thousands_separators_are_accepted(valid_record):
    assert validate({**valid_record, "monthly_income": "12,500"})["monthly_income"] == 12500


def test_an_out_of_range_age_does_not_add_a_second_misleading_error(valid_record):
    with pytest.raises(ValidationError) as caught:
        validate({**valid_record, "age": 10, "years_at_company": 5})
    assert list(caught.value.errors) == ["age"]


def test_every_error_message_can_be_forced_at_once(valid_record):
    record = {**valid_record, "age": 5, "monthly_income": 0, "years_at_company": -1,
              "job_satisfaction": 9, "overtime": "x", "distance_from_home": -3,
              "full_name": ""}
    with pytest.raises(ValidationError) as caught:
        validate(record)
    assert set(caught.value.errors) == {"age", "monthly_income", "years_at_company",
                                        "job_satisfaction", "overtime", "distance_from_home",
                                        "full_name"}


# ---- guideline-based tests of the import (empty input, one item, many items, bad shape) ----

from attrition.importer import check_columns, import_rows, read_rows  # noqa: E402


def test_guideline_a_file_with_only_a_header_gives_no_records_and_reports_all_columns(tmp_path,
                                                                                      valid_record):
    path = tmp_path / "header_only.csv"
    path.write_text(",".join(valid_record) + "\n")
    rows = read_rows(path)
    assert rows == [] and import_rows(rows).accepted_count == 0
    assert check_columns(rows)  # an empty file cannot be trusted to hold the columns


def test_guideline_a_zero_length_file_gives_no_records(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("")
    assert read_rows(path) == []


def test_guideline_a_single_row_file_is_imported(tmp_path, valid_record):
    path = tmp_path / "one.csv"
    values = ",".join(str(v) for v in valid_record.values())
    path.write_text(",".join(valid_record) + "\n" + values + "\n")
    assert import_rows(read_rows(path)).accepted_count == 1


def test_guideline_the_same_input_repeated_is_refused_after_the_first(valid_record):
    report = import_rows([valid_record] * 5)
    assert report.accepted_count == 1 and report.rejected_count == 4


def test_guideline_an_excel_file_skips_blank_rows_and_short_rows(tmp_path, valid_record):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.append(list(valid_record))
    sheet.append(list(valid_record.values()))
    sheet.append([None] * len(valid_record))          # blank spacer row
    sheet.append(["E-9100", "Short Row"])             # row with missing cells
    path = tmp_path / "staff.xlsx"
    book.save(path)
    report = import_rows(read_rows(path))
    assert report.accepted_count == 1 and report.rejected_count == 1
    assert report.rejected[0][0] == 4  # blank row 3 still counts
