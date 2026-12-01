"""Data access layer: SQLite schema and connection handling."""

import sqlite3
from pathlib import Path

from . import config

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('hr_staff', 'department_manager')),
    department    TEXT
);

CREATE TABLE IF NOT EXISTS employees (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_no        TEXT NOT NULL UNIQUE,
    full_name          TEXT NOT NULL,
    department         TEXT NOT NULL,
    job_role           TEXT NOT NULL,
    age                INTEGER NOT NULL,
    monthly_income     REAL NOT NULL,
    years_at_company   REAL NOT NULL,
    job_satisfaction   INTEGER NOT NULL,
    overtime           INTEGER NOT NULL,
    distance_from_home REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS assessments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id   INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    probability   REAL NOT NULL,
    band          TEXT NOT NULL,
    model_version TEXT NOT NULL,
    factors_json  TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS follow_ups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    action      TEXT NOT NULL,
    author      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_assessments_employee ON assessments(employee_id);
CREATE INDEX IF NOT EXISTS ix_follow_ups_employee ON follow_ups(employee_id);
CREATE INDEX IF NOT EXISTS ix_employees_department ON employees(department);
"""


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """Open a connection with foreign keys enabled and row access by column name."""
    target = Path(path) if path else config.DATABASE_PATH
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread is relaxed because the web layer opens one connection per
    # request and hands it to a handler that may run on a different worker thread.
    # The connection is never shared between two requests, so no concurrent use occurs.
    conn = sqlite3.connect(
        str(target), detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
