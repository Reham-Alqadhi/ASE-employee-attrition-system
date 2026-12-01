"""Repository: all SQL lives here, so the service layer stays free of database details."""

import json
import sqlite3

from .auth import hash_password
from .errors import NotFound
from .models import Assessment, Employee, Factor, FollowUp, User, utc_now


# ----------------------------------------------------------------- users
def create_user(conn: sqlite3.Connection, username: str, password: str, role: str,
                department: str | None = None) -> User:
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, role, department) VALUES (?, ?, ?, ?)",
        (username, hash_password(password), role, department),
    )
    conn.commit()
    return User(username=username, role=role, department=department, id=cur.lastrowid)


def get_user(conn: sqlite3.Connection, username: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def list_users(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, username, role, department FROM users ORDER BY role, username"
    ).fetchall()


def list_departments(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT DISTINCT department FROM employees ORDER BY department").fetchall()
    return [r["department"] for r in rows]


# ------------------------------------------------------------- employees
def _row_to_employee(row: sqlite3.Row) -> Employee:
    return Employee(
        id=row["id"],
        employee_no=row["employee_no"],
        full_name=row["full_name"],
        department=row["department"],
        job_role=row["job_role"],
        age=row["age"],
        monthly_income=row["monthly_income"],
        years_at_company=row["years_at_company"],
        job_satisfaction=row["job_satisfaction"],
        overtime=bool(row["overtime"]),
        distance_from_home=row["distance_from_home"],
    )


def add_employee(conn: sqlite3.Connection, record: dict) -> Employee:
    cur = conn.execute(
        """INSERT INTO employees
           (employee_no, full_name, department, job_role, age, monthly_income,
            years_at_company, job_satisfaction, overtime, distance_from_home)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            record["employee_no"], record["full_name"], record["department"],
            record["job_role"], record["age"], record["monthly_income"],
            record["years_at_company"], record["job_satisfaction"],
            int(bool(record["overtime"])), record["distance_from_home"],
        ),
    )
    conn.commit()
    return get_employee(conn, cur.lastrowid)


def update_employee(conn: sqlite3.Connection, employee_id: int, record: dict) -> Employee:
    get_employee(conn, employee_id)          # raises NotFound when absent
    conn.execute(
        """UPDATE employees SET employee_no = ?, full_name = ?, department = ?, job_role = ?,
                  age = ?, monthly_income = ?, years_at_company = ?, job_satisfaction = ?,
                  overtime = ?, distance_from_home = ? WHERE id = ?""",
        (
            record["employee_no"], record["full_name"], record["department"],
            record["job_role"], record["age"], record["monthly_income"],
            record["years_at_company"], record["job_satisfaction"],
            int(bool(record["overtime"])), record["distance_from_home"], employee_id,
        ),
    )
    conn.commit()
    return get_employee(conn, employee_id)


def delete_employee(conn: sqlite3.Connection, employee_id: int) -> Employee:
    """Remove an employee. The foreign keys remove the assessments and follow-up actions too."""
    employee = get_employee(conn, employee_id)          # raises NotFound when absent
    conn.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
    conn.commit()
    return employee


def get_employee(conn: sqlite3.Connection, employee_id: int) -> Employee:
    row = conn.execute("SELECT * FROM employees WHERE id = ?", (employee_id,)).fetchone()
    if row is None:
        raise NotFound(f"employee {employee_id} does not exist")
    return _row_to_employee(row)


def list_employees(conn: sqlite3.Connection, department: str | None = None) -> list[Employee]:
    if department:
        rows = conn.execute(
            "SELECT * FROM employees WHERE department = ? ORDER BY full_name", (department,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM employees ORDER BY full_name").fetchall()
    return [_row_to_employee(r) for r in rows]


def employee_exists(conn: sqlite3.Connection, employee_no: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM employees WHERE employee_no = ?", (employee_no,)
    ).fetchone()
    return row is not None


# ----------------------------------------------------------- assessments
def save_assessment(conn: sqlite3.Connection, assessment: Assessment) -> Assessment:
    cur = conn.execute(
        """INSERT INTO assessments
           (employee_id, probability, band, model_version, factors_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            assessment.employee_id, assessment.probability, assessment.band,
            assessment.model_version,
            json.dumps([f.as_dict() for f in assessment.factors]),
            assessment.created_at.isoformat(),
        ),
    )
    conn.commit()
    assessment.id = cur.lastrowid
    return assessment


def _row_to_assessment(row: sqlite3.Row) -> Assessment:
    return Assessment(
        id=row["id"],
        employee_id=row["employee_id"],
        probability=row["probability"],
        band=row["band"],
        model_version=row["model_version"],
        factors=[Factor(**f) for f in json.loads(row["factors_json"])],
        created_at=row["created_at"],
    )


def assessment_history(conn: sqlite3.Connection, employee_id: int) -> list[Assessment]:
    rows = conn.execute(
        "SELECT * FROM assessments WHERE employee_id = ?"
        " ORDER BY datetime(created_at) DESC, id DESC",
        (employee_id,),
    ).fetchall()
    return [_row_to_assessment(r) for r in rows]


def latest_assessments(conn: sqlite3.Connection, department: str | None = None) -> list[dict]:
    """One row per employee holding the most recent assessment, if any."""
    sql = """
        SELECT e.id AS employee_id, e.employee_no, e.full_name, e.department, e.job_role,
               a.probability, a.band, a.created_at
        FROM employees e
        LEFT JOIN assessments a
               ON a.id = (SELECT id FROM assessments
                          WHERE employee_id = e.id
                          ORDER BY datetime(created_at) DESC, id DESC LIMIT 1)
    """
    params: tuple = ()
    if department:
        sql += " WHERE e.department = ?"
        params = (department,)
    sql += " ORDER BY a.probability DESC NULLS LAST, e.full_name"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


# ------------------------------------------------------------ follow-ups
def add_follow_up(conn: sqlite3.Connection, employee_id: int, action: str,
                  author: str) -> FollowUp:
    get_employee(conn, employee_id)
    created = utc_now()
    cur = conn.execute(
        "INSERT INTO follow_ups (employee_id, action, author, created_at) VALUES (?, ?, ?, ?)",
        (employee_id, action, author, created.isoformat()),
    )
    conn.commit()
    return FollowUp(id=cur.lastrowid, employee_id=employee_id, action=action,
                    author=author, created_at=created)


def list_follow_ups(conn: sqlite3.Connection, employee_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM follow_ups WHERE employee_id = ?"
        " ORDER BY datetime(created_at) DESC, id DESC",
        (employee_id,),
    ).fetchall()
    return [dict(r) for r in rows]
