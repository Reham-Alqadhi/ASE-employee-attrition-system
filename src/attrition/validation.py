"""Validation rules for an employee record (user story S5).

The rules are intentionally explicit rather than schema-driven: each rule maps to an
acceptance criterion in the product backlog and to a unit test in tests/test_validation.py.
"""

from .errors import ValidationError
from .models import EMPLOYEE_FIELDS

REQUIRED = EMPLOYEE_FIELDS

TRUE_VALUES = {"yes", "y", "true", "1"}
FALSE_VALUES = {"no", "n", "false", "0"}


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    raise ValueError("expected yes/no")


def _as_number(value, cast):
    if isinstance(value, str):
        value = value.strip().replace(",", "")
    if value == "" or value is None:
        raise ValueError("missing")
    return cast(value)


def validate(record: dict) -> dict:
    """Validate and normalise one employee record.

    Returns the cleaned record. Raises ValidationError with one message per field.
    """
    errors: dict[str, str] = {}
    clean: dict = {}

    for field_name in REQUIRED:
        if field_name not in record or record[field_name] in (None, ""):
            errors[field_name] = "required value is missing"

    def check(name, fn):
        if name in errors:
            return
        try:
            clean[name] = fn(record[name])
        except (ValueError, TypeError) as exc:
            errors[name] = str(exc) if str(exc) else "invalid value"

    check("employee_no", lambda v: str(v).strip())
    check("full_name", lambda v: str(v).strip())
    check("department", lambda v: str(v).strip())
    check("job_role", lambda v: str(v).strip())
    check("age", lambda v: int(_as_number(v, float)))
    check("monthly_income", lambda v: float(_as_number(v, float)))
    check("years_at_company", lambda v: float(_as_number(v, float)))
    check("job_satisfaction", lambda v: int(_as_number(v, float)))
    check("overtime", _as_bool)
    check("distance_from_home", lambda v: float(_as_number(v, float)))

    if "age" in clean and not 18 <= clean["age"] <= 70:
        errors["age"] = "must be between 18 and 70"
    if "monthly_income" in clean and clean["monthly_income"] <= 0:
        errors["monthly_income"] = "must be greater than zero"
    if "years_at_company" in clean and clean["years_at_company"] < 0:
        errors["years_at_company"] = "cannot be negative"
    if "job_satisfaction" in clean and clean["job_satisfaction"] not in (1, 2, 3, 4):
        errors["job_satisfaction"] = "must be between 1 and 4"
    if "distance_from_home" in clean and clean["distance_from_home"] < 0:
        errors["distance_from_home"] = "cannot be negative"
    # Cross-field rule. It is only meaningful once both fields are individually valid,
    # otherwise an out-of-range age would report a second, misleading error.
    if (
        "age" not in errors
        and "years_at_company" not in errors
        and clean.get("years_at_company", 0) > clean.get("age", 0) - 17
    ):
        errors["years_at_company"] = "is not consistent with the employee's age"

    if errors:
        raise ValidationError(errors)
    return clean


def is_valid(record: dict) -> bool:
    try:
        validate(record)
    except ValidationError:
        return False
    return True
