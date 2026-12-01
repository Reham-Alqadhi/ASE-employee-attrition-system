"""Application layer: the use cases of the system and the access rules that guard them.

Every use case takes the acting user, so authorisation is enforced in one place rather
than being scattered through the interface.
"""

import csv
import io
import re
import sqlite3
from pathlib import Path

from . import repository as repo
from .auth import verify_password
from .errors import AccessDenied, ValidationError
from .importer import ImportReport, check_columns, import_rows, read_rows
from .models import ROLE_HR, ROLE_MANAGER, Assessment, Employee, User
from .predictor import band_for, load_model
from .recommendations import recommend
from .validation import validate

USERNAME_RULE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,39}$")


class AttritionService:
    def __init__(self, conn: sqlite3.Connection, model=None):
        self.conn = conn
        self.model = model or load_model()

    # -------------------------------------------------------- authentication
    def authenticate(self, username: str, password: str) -> User | None:
        row = repo.get_user(self.conn, username)
        if row is None or not verify_password(password, row["password_hash"]):
            return None
        return User(id=row["id"], username=row["username"], role=row["role"],
                    department=row["department"])

    # ------------------------------------------------------- access control
    @staticmethod
    def _assert_can_see(user: User, employee: Employee) -> None:
        if user.role == ROLE_HR:
            return
        if user.role == ROLE_MANAGER and employee.department == user.department:
            return
        raise AccessDenied(
            f"user '{user.username}' may not access employees of {employee.department}"
        )

    @staticmethod
    def _assert_hr(user: User, action: str) -> None:
        if user.role != ROLE_HR:
            raise AccessDenied(f"only HR staff may {action}")

    def scope(self, user: User) -> str | None:
        """The department a user is limited to, or None for organisation-wide access."""
        return None if user.role == ROLE_HR else user.department

    # -------------------------------------------------------------- accounts
    def list_accounts(self, user: User) -> list[dict]:
        self._assert_hr(user, "view accounts")
        return [dict(r) for r in repo.list_users(self.conn)]

    def departments(self, user: User) -> list[str]:
        self._assert_hr(user, "view departments")
        return repo.list_departments(self.conn)

    def create_manager_account(self, user: User, username: str, password: str,
                               confirm: str, department: str) -> User:
        """HR creates a department manager account limited to one department."""
        self._assert_hr(user, "create accounts")
        username = (username or "").strip().lower()
        errors: dict[str, str] = {}
        if not USERNAME_RULE.match(username):
            errors["username"] = ("must be 3 to 40 characters: lower-case letters, digits, "
                                  "dots, dashes or underscores")
        elif repo.get_user(self.conn, username) is not None:
            errors["username"] = "is already in use"
        if department not in repo.list_departments(self.conn):
            errors["department"] = "must be a department that has employees"
        if len(password or "") < 8:
            errors["password"] = "must be at least 8 characters long"  # nosec B105 - a message, not a credential
        elif password != confirm:
            errors["confirm"] = "does not match the password"
        if errors:
            raise ValidationError(errors)
        return repo.create_user(self.conn, username, password, ROLE_MANAGER, department=department)

    # ----------------------------------------------------- employee records
    def add_employee(self, user: User, record: dict) -> Employee:
        self._assert_hr(user, "add employees")
        clean = validate(record)
        return repo.add_employee(self.conn, clean)

    def update_employee(self, user: User, employee_id: int, record: dict) -> Employee:
        self._assert_hr(user, "update employees")
        clean = validate(record)
        return repo.update_employee(self.conn, employee_id, clean)

    def delete_employee(self, user: User, employee_id: int) -> Employee:
        self._assert_hr(user, "delete employees")
        return repo.delete_employee(self.conn, employee_id)

    def get_employee(self, user: User, employee_id: int) -> Employee:
        employee = repo.get_employee(self.conn, employee_id)
        self._assert_can_see(user, employee)
        return employee

    def list_employees(self, user: User) -> list[Employee]:
        return repo.list_employees(self.conn, self.scope(user))

    def import_file(self, user: User, path: Path | str) -> ImportReport:
        self._assert_hr(user, "import employee data")
        rows = read_rows(path)
        missing = check_columns(rows)
        if missing:
            raise ValidationError({c: "column missing from the file" for c in missing})
        existing = {e.employee_no for e in repo.list_employees(self.conn)}
        report = import_rows(rows, seen=existing)
        for clean in report.accepted:
            repo.add_employee(self.conn, clean)
        return report

    # --------------------------------------------------------- risk results
    def assess(self, user: User, employee_id: int) -> Assessment:
        employee = self.get_employee(user, employee_id)
        probability, factors = self.model.predict(employee.as_dict())
        assessment = Assessment(
            employee_id=employee.id,
            probability=probability,
            band=band_for(probability),
            model_version=self.model.version,
            factors=factors,
        )
        return repo.save_assessment(self.conn, assessment)

    def history(self, user: User, employee_id: int) -> list[Assessment]:
        self.get_employee(user, employee_id)
        return repo.assessment_history(self.conn, employee_id)

    def recommendations(self, assessment: Assessment) -> list[str]:
        return recommend(assessment.factors, assessment.band)

    # ------------------------------------------------------------ dashboard
    def overview(self, user: User) -> dict:
        rows = repo.latest_assessments(self.conn, self.scope(user))
        counts = {"High": 0, "Medium": 0, "Low": 0, "Not assessed": 0}
        for row in rows:
            counts[row["band"] or "Not assessed"] += 1
        return {"rows": rows, "counts": counts, "total": len(rows)}

    def export_risk_report(self, user: User) -> str:
        """The risk report as CSV text, limited to the employees this user may see.

        The rows come from overview(), so a manager can never export another
        department: the same scope rule that limits the screens limits the file.
        """
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["employee_no", "full_name", "department", "job_role",
                         "risk_probability", "risk_band", "assessed_at"])
        for row in self.overview(user)["rows"]:
            probability = "" if row["probability"] is None else f"{row['probability']:.4f}"
            writer.writerow([_safe_cell(v) for v in (
                row["employee_no"], row["full_name"], row["department"], row["job_role"],
                probability, row["band"] or "Not assessed", row["created_at"] or "")])
        return out.getvalue()

    def group_insight(self, user: User, dimension: str = "department") -> list[dict]:
        if dimension not in {"department", "job_role"}:
            raise ValueError("dimension must be 'department' or 'job_role'")
        rows = repo.latest_assessments(self.conn, self.scope(user))
        groups: dict[str, dict] = {}
        for row in rows:
            key = row[dimension]
            group = groups.setdefault(key, {"group": key, "employees": 0, "high": 0, "scored": 0,
                                            "sum": 0.0})
            group["employees"] += 1
            if row["probability"] is not None:
                group["scored"] += 1
                group["sum"] += row["probability"]
                if row["band"] == "High":
                    group["high"] += 1
        out = []
        for group in groups.values():
            average = group["sum"] / group["scored"] if group["scored"] else None
            out.append({
                "group": group["group"],
                "employees": group["employees"],
                "high_risk": group["high"],
                "average_probability": round(average, 4) if average is not None else None,
            })
        out.sort(key=lambda g: (g["average_probability"] is None, -(g["average_probability"] or 0)))
        return out

    # ----------------------------------------------------------- follow-ups
    def record_follow_up(self, user: User, employee_id: int, action: str):
        if not action or not action.strip():
            raise ValidationError({"action": "cannot be empty"})
        self.get_employee(user, employee_id)
        return repo.add_follow_up(self.conn, employee_id, action.strip(), user.username)

    def follow_ups(self, user: User, employee_id: int) -> list[dict]:
        self.get_employee(user, employee_id)
        return repo.list_follow_ups(self.conn, employee_id)


def _safe_cell(value) -> str:
    """Stop a spreadsheet from running a cell as a formula (CSV injection)."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
