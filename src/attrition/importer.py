"""Bulk import of employee records from CSV or Excel (user story S2).

The importer never raises on a bad row: it returns a report naming every rejected row and
the reason, which is what the acceptance criteria require.
"""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ValidationError
from .models import EMPLOYEE_FIELDS
from .validation import validate


@dataclass
class ImportReport:
    accepted: list[dict] = field(default_factory=list)
    rejected: list[tuple[int, str]] = field(default_factory=list)

    @property
    def accepted_count(self) -> int:
        return len(self.accepted)

    @property
    def rejected_count(self) -> int:
        return len(self.rejected)

    def summary(self) -> str:
        return f"{self.accepted_count} record(s) accepted, {self.rejected_count} rejected"


class Row(dict):
    """A data row that remembers its line number in the file, blank rows included."""

    number: int = 0


def _read_csv(path: Path) -> list[dict]:
    """Read a CSV file. utf-8-sig strips the byte-order mark Excel writes on export."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = []
        for number, record in enumerate(csv.DictReader(handle), start=2):
            row = Row(record)
            row.number = number
            rows.append(row)
        return rows


def _read_excel(path: Path) -> list[dict]:
    """Read the first worksheet of an Excel file.

    read_only keeps memory flat on large files. openpyxl is the only reader the system
    needs, which keeps the runtime image small: no pandas and no pyarrow.
    """
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book.active.iter_rows(values_only=True)
        try:
            header = [str(c).strip() if c is not None else "" for c in next(rows)]
        except StopIteration:
            return []
        records = []
        for number, values in enumerate(rows, start=2):
            # Spreadsheets often carry blank spacer rows; they are not data, but they
            # still count when numbering, so a reported row matches the sheet.
            if all(v is None or str(v).strip() == "" for v in values):
                continue
            # strict=False: a short or over-long row is data to be validated and
            # reported, not a reason to abort reading the whole file.
            row = Row(zip(header, values, strict=False))
            row.number = number
            records.append(row)
        return records
    finally:
        book.close()


def read_rows(path: Path | str) -> list[dict]:
    """Read a CSV or Excel file into a list of dictionaries, one per data row."""
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        return _read_excel(path)
    return _read_csv(path)


def check_columns(rows: list[dict]) -> list[str]:
    """Return the required columns that are missing from the file."""
    if not rows:
        return list(EMPLOYEE_FIELDS)
    present = set(rows[0].keys())
    return [c for c in EMPLOYEE_FIELDS if c not in present]


def import_rows(rows: list[dict], seen: set[str] | None = None) -> ImportReport:
    """Validate every row. Row numbers follow the spreadsheet (header is row 1)."""
    report = ImportReport()
    seen = set() if seen is None else set(seen)
    for position, row in enumerate(rows, start=2):
        index = getattr(row, "number", 0) or position
        try:
            clean = validate(row)
        except ValidationError as exc:
            report.rejected.append((index, str(exc)))
            continue
        if clean["employee_no"] in seen:
            report.rejected.append((index, "employee_no: duplicate of an existing record"))
            continue
        seen.add(clean["employee_no"])
        report.accepted.append(clean)
    return report
