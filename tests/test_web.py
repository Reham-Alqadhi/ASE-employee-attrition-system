"""End-to-end tests for the web layer.

These exercise the real HTTP stack through Starlette's test client: routing, session
cookies, CSRF, role enforcement and rendering. They use a database file in a temporary
directory, so no test touches the development data.
"""

import pytest
from fastapi.testclient import TestClient

from attrition import repository as repo
from attrition.bootstrap import seed
from attrition.db import connect
from attrition.web.app import create_app
from attrition.web.security import SESSION_COOKIE


@pytest.fixture
def app(tmp_path):
    database = tmp_path / "test.db"
    conn = connect(database)
    seed(conn, with_demo=True)
    conn.close()
    return create_app(database)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def _csrf(client, path="/login") -> str:
    """Read the CSRF token out of the rendered form."""
    html = client.get(path).text
    marker = 'name="csrf_token" value="'
    start = html.index(marker) + len(marker)
    return html[start:html.index('"', start)]


def sign_in(client, username="hr", password="hr-password"):
    token = _csrf(client)
    return client.post("/login", data={"username": username, "password": password,
                                       "csrf_token": token}, follow_redirects=False)


# ------------------------------------------------------------------ access

def test_an_anonymous_visitor_is_sent_to_the_sign_in_page(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_valid_credentials_start_a_session(client):
    response = sign_in(client)
    assert response.status_code == 303
    assert SESSION_COOKIE in response.cookies


def test_wrong_credentials_are_refused_without_saying_why(client):
    token = _csrf(client)
    response = client.post("/login", data={"username": "hr", "password": "wrong",
                                           "csrf_token": token})
    assert response.status_code == 401
    assert "do not match an account" in response.text
    assert "username" not in response.text.lower().split("those details")[1][:60]


def test_repeated_failures_lock_the_account_out(client):
    for _ in range(5):
        token = _csrf(client)
        client.post("/login", data={"username": "hr", "password": "wrong", "csrf_token": token})
    token = _csrf(client)
    response = client.post("/login", data={"username": "hr", "password": "hr-password",
                                           "csrf_token": token})
    assert response.status_code == 429
    assert "Too many attempts" in response.text


def test_a_form_without_a_valid_token_is_rejected(client):
    response = client.post("/login", data={"username": "hr", "password": "hr-password",
                                           "csrf_token": "forged"})
    assert response.status_code == 403


# ------------------------------------------------------------- the pages

def test_the_overview_lists_the_demo_workforce(client):
    sign_in(client)
    response = client.get("/")
    assert response.status_code == 200
    assert "Where the workforce stands" in response.text


def test_an_employee_can_be_assessed_and_the_result_is_shown(client):
    sign_in(client)
    token = _csrf(client, "/employees/1")
    client.post("/employees/1/assess", data={"csrf_token": token}, follow_redirects=True)
    page = client.get("/employees/1").text
    assert "Attrition risk" in page
    assert "raising this result" in page or "keeping this result low" in page


def test_an_invalid_new_employee_reports_every_problem_at_once(client):
    sign_in(client)
    token = _csrf(client, "/employees/new")
    response = client.post("/employees/new", data={
        "csrf_token": token, "employee_no": "E-1", "full_name": "A", "department": "Sales",
        "job_role": "Analyst", "age": "9", "monthly_income": "-5", "years_at_company": "2",
        "job_satisfaction": "9", "overtime": "no", "distance_from_home": "3",
    })
    assert response.status_code == 400
    assert "Check the 3 highlighted fields" in response.text


def test_a_valid_new_employee_is_saved(client):
    sign_in(client)
    token = _csrf(client, "/employees/new")
    response = client.post("/employees/new", data={
        "csrf_token": token, "employee_no": "E-7777", "full_name": "New Starter",
        "department": "Finance", "job_role": "Analyst", "age": "31",
        "monthly_income": "8000", "years_at_company": "4", "job_satisfaction": "3",
        "overtime": "no", "distance_from_home": "6",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "New Starter" in response.text


def test_a_follow_up_action_is_recorded_against_the_employee(client):
    sign_in(client)
    token = _csrf(client, "/employees/1")
    client.post("/employees/1/follow-up",
                data={"csrf_token": token, "action": "Met the employee about workload."},
                follow_redirects=True)
    assert "Met the employee about workload." in client.get("/employees/1").text


def test_insights_group_the_workforce(client):
    sign_in(client)
    assert "Departments" in client.get("/insights?dimension=department").text
    assert "Job roles" in client.get("/insights?dimension=job_role").text


# ------------------------------------------------------- role enforcement

def test_a_manager_sees_only_their_own_department(client):
    sign_in(client, "sales.manager", "manager-password")
    page = client.get("/employees").text
    assert "Rawan Al Harbi" in page           # Sales
    assert "Nasser Al Dossari" not in page    # Engineering


def test_a_manager_cannot_open_an_employee_outside_their_department(app, client):
    conn = connect(app.state.database_path)
    outside = [e for e in repo.list_employees(conn) if e.department != "Sales"][0]
    conn.close()
    sign_in(client, "sales.manager", "manager-password")
    response = client.get(f"/employees/{outside.id}")
    assert response.status_code == 403


def test_a_manager_cannot_reach_the_import_page(client):
    sign_in(client, "sales.manager", "manager-password")
    assert client.get("/import").status_code == 403


def test_a_manager_cannot_add_an_employee(client):
    sign_in(client, "sales.manager", "manager-password")
    assert client.get("/employees/new").status_code == 403


# --------------------------------------------------------------- hardening

def test_every_response_carries_the_security_headers(client):
    response = client.get("/login")
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_the_session_cookie_is_not_readable_by_scripts(client):
    response = sign_in(client)
    assert "httponly" in response.headers["set-cookie"].lower()


def test_a_tampered_session_cookie_is_ignored(client):
    sign_in(client)
    client.cookies.set(SESSION_COOKIE, "not-a-valid-signed-value")
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303


def test_an_upload_with_the_wrong_file_type_is_refused(client):
    sign_in(client)
    token = _csrf(client, "/import")
    response = client.post("/import", data={"csrf_token": token},
                           files={"file": ("payload.exe", b"binary", "application/octet-stream")})
    assert response.status_code == 400
    assert ".csv and .xlsx" in response.text


def test_a_csv_upload_reports_accepted_and_rejected_rows(client):
    sign_in(client)
    token = _csrf(client, "/import")
    csv_bytes = (
        b"employee_no,full_name,department,job_role,age,monthly_income,"
        b"years_at_company,job_satisfaction,overtime,distance_from_home\n"
        b"E-5001,Good Row,Finance,Analyst,30,7000,3,3,no,8\n"
        b"E-5002,Bad Row,Finance,Analyst,999,7000,3,3,no,8\n"
    )
    response = client.post("/import", data={"csrf_token": token},
                           files={"file": ("people.csv", csv_bytes, "text/csv")})
    assert response.status_code == 200
    assert "1</b>" in response.text.replace(" ", "").replace("\n", "") or "Row 3" in response.text


def test_health_reports_the_database_is_reachable(client):
    assert client.get("/health").json() == {"status": "ok"}


# ------------------------------------------------------------ more routes

def test_an_employee_record_can_be_edited_by_hr(client):
    sign_in(client)
    token = _csrf(client, "/employees/1/edit")
    response = client.post("/employees/1/edit", data={
        "csrf_token": token, "employee_no": "E-1001", "full_name": "Rawan Al Harbi",
        "department": "Sales", "job_role": "Senior Executive", "age": "30",
        "monthly_income": "4800", "years_at_company": "3", "job_satisfaction": "3",
        "overtime": "no", "distance_from_home": "18",
    }, follow_redirects=True)
    assert response.status_code == 200
    assert "Senior Executive" in response.text


def test_an_unknown_employee_returns_not_found(client):
    sign_in(client)
    assert client.get("/employees/4242").status_code == 404


def test_an_empty_follow_up_is_refused_with_a_message(client):
    sign_in(client)
    token = _csrf(client, "/employees/1")
    response = client.post("/employees/1/follow-up",
                           data={"csrf_token": token, "action": "   "},
                           follow_redirects=True)
    assert "Write what was done" in response.text


def test_signing_out_clears_the_session(client):
    sign_in(client)
    token = _csrf(client, "/employees")
    client.post("/logout", data={"csrf_token": token}, follow_redirects=False)
    assert client.get("/", follow_redirects=False).status_code == 303


def test_the_employee_list_can_be_searched_and_filtered(client):
    sign_in(client)
    assert "Nasser Al Dossari" in client.get("/employees?q=engineering").text
    assert "Nasser Al Dossari" not in client.get("/employees?q=zzz").text
    assert client.get("/employees?band=High").status_code == 200


def test_an_unknown_insight_dimension_falls_back_to_department(client):
    sign_in(client)
    assert "Departments" in client.get("/insights?dimension=nonsense").text


def test_an_empty_upload_asks_for_a_file(client):
    sign_in(client)
    token = _csrf(client, "/import")
    response = client.post("/import", data={"csrf_token": token})
    assert response.status_code == 400
    assert "Choose a file first" in response.text


def test_a_file_that_is_not_a_spreadsheet_is_reported_not_crashed(client):
    sign_in(client)
    token = _csrf(client, "/import")
    response = client.post("/import", data={"csrf_token": token},
                           files={"file": ("broken.xlsx", b"not really a workbook",
                                           "application/vnd.ms-excel")})
    assert response.status_code == 400
    assert "could not be read" in response.text


def test_an_import_missing_a_required_column_names_it(client):
    sign_in(client)
    token = _csrf(client, "/import")
    response = client.post("/import", data={"csrf_token": token},
                           files={"file": ("short.csv", b"employee_no,full_name\nE-1,A\n",
                                           "text/csv")})
    assert response.status_code == 400
    assert "missing required columns" in response.text
    assert "job_satisfaction" in response.text


# ------------------------------------------------- startup data directory check

def test_startup_refuses_a_data_directory_it_cannot_write_to(tmp_path, monkeypatch):
    """A root-owned Docker volume must produce an instruction, not a traceback."""
    from attrition import config
    from attrition.web import app as web_app

    blocker = tmp_path / "not-a-directory"
    blocker.write_text("")
    monkeypatch.setattr(config, "DATABASE_PATH", blocker / "data" / "attrition.db")

    with pytest.raises(SystemExit) as raised:
        web_app._check_data_directory()
    message = str(raised.value)
    assert "cannot be written to" in message
    assert "docker compose down -v" in message


def test_startup_accepts_a_writable_data_directory(tmp_path, monkeypatch):
    from attrition import config
    from attrition.web import app as web_app

    monkeypatch.setattr(config, "DATABASE_PATH", tmp_path / "data" / "attrition.db")
    web_app._check_data_directory()                     # must not raise
    assert (tmp_path / "data").is_dir()
    assert not list((tmp_path / "data").iterdir())      # the probe file is cleaned up


# ------------------------------------------------------------ risk report export

def test_hr_can_export_the_risk_report_as_csv(client):
    sign_in(client)
    response = client.get("/export/risk-report.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    lines = response.text.strip().splitlines()
    assert lines[0].startswith("employee_no,full_name,department")
    assert len(lines) == 13                       # header plus the 12 demo employees


def test_a_manager_exports_only_their_own_department(client):
    sign_in(client, "sales.manager", "manager-password")
    text = client.get("/export/risk-report.csv").text
    assert "Rawan Al Harbi" in text               # Sales
    assert "Nasser Al Dossari" not in text        # Engineering


def test_the_export_requires_a_session(client):
    response = client.get("/export/risk-report.csv", follow_redirects=False)
    assert response.status_code == 303


def test_a_cell_that_looks_like_a_formula_is_neutralised():
    from attrition.service import _safe_cell
    assert _safe_cell("=SUM(A1:A9)") == "'=SUM(A1:A9)"
    assert _safe_cell("Ordinary Name") == "Ordinary Name"


# ---------------------------------------------------------------- accounts

def _create_manager(client, **overrides):
    data = {"username": "sales.two", "department": "Sales", "password": "long-enough-1",
            "confirm": "long-enough-1", "csrf_token": _csrf(client, "/users")}
    data.update(overrides)
    return client.post("/users", data=data, follow_redirects=False)


def test_hr_can_create_a_manager_who_then_signs_in_scoped_to_the_department(client):
    sign_in(client)
    assert _create_manager(client).status_code == 303
    assert "sales.two" in client.get("/users").text
    client.post("/logout", data={"csrf_token": _csrf(client, "/users")})
    response = sign_in(client, "sales.two", "long-enough-1")
    assert response.status_code == 303
    page = client.get("/employees").text
    assert "Rawan Al Harbi" in page
    assert "Yousef Al Rashid" not in page


def test_a_manager_cannot_open_or_use_the_accounts_page(client):
    sign_in(client, "sales.manager", "manager-password")
    assert client.get("/users").status_code == 403
    token = _csrf(client, "/employees")
    response = client.post("/users", data={"username": "x.y.z", "department": "Sales",
                                           "password": "long-enough-1",
                                           "confirm": "long-enough-1",
                                           "csrf_token": token})
    assert response.status_code == 403


def test_account_form_reports_every_problem(client):
    sign_in(client)
    response = _create_manager(client, username="Bad Name!", department="Nowhere",
                               password="short", confirm="other")
    assert response.status_code == 400
    for text in ("Username", "Department", "Password"):
        assert text in response.text


def test_duplicate_username_and_mismatched_confirmation_are_refused(client):
    sign_in(client)
    assert _create_manager(client, username="hr").status_code == 400
    assert _create_manager(client, confirm="different-1").status_code == 400


def test_account_form_without_csrf_token_is_rejected(client):
    sign_in(client)
    response = client.post("/users", data={"username": "a.b.c", "department": "Sales",
                                           "password": "long-enough-1",
                                           "confirm": "long-enough-1"})
    assert response.status_code in (400, 403)


# ------------------------------------------------------------- deleting an employee
def _first_employee_id(client) -> int:
    page = client.get("/employees").text
    import re
    return int(re.search(r'href="/employees/(\d+)"', page).group(1))


def test_hr_can_delete_an_employee_after_confirming(client):
    sign_in(client)
    employee_id = _first_employee_id(client)
    token = _csrf(client, "/employees")
    client.post(f"/employees/{employee_id}/assess", data={"csrf_token": token})
    confirm = client.get(f"/employees/{employee_id}/delete")
    assert confirm.status_code == 200
    assert "cannot be undone" in confirm.text
    response = client.post(f"/employees/{employee_id}/delete", data={"csrf_token": token},
                           follow_redirects=False)
    assert response.status_code == 303
    assert "was deleted" in client.get("/employees").text
    assert client.get(f"/employees/{employee_id}").status_code == 404


def test_deleting_an_employee_removes_assessments_and_follow_ups(app, client):
    sign_in(client)
    employee_id = _first_employee_id(client)
    token = _csrf(client, "/employees")
    client.post(f"/employees/{employee_id}/assess", data={"csrf_token": token})
    client.post(f"/employees/{employee_id}/follow-up",
                data={"action": "Talked about growth", "csrf_token": token})
    client.post(f"/employees/{employee_id}/delete", data={"csrf_token": token})
    conn = connect(app.state.database_path)
    for table in ("assessments", "follow_ups"):
        count = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE employee_id = ?",
                             (employee_id,)).fetchone()[0]
        assert count == 0
    conn.close()


def test_a_manager_cannot_delete_an_employee(client):
    sign_in(client, "sales.manager", "manager-password")
    employee_id = _first_employee_id(client)
    token = _csrf(client, "/employees")
    assert client.get(f"/employees/{employee_id}/delete").status_code == 403
    assert client.post(f"/employees/{employee_id}/delete",
                       data={"csrf_token": token}).status_code == 403
    assert client.get(f"/employees/{employee_id}").status_code == 200


def test_deleting_without_a_token_or_a_missing_employee_is_refused(client):
    sign_in(client)
    employee_id = _first_employee_id(client)
    assert client.post(f"/employees/{employee_id}/delete", data={}).status_code in (400, 403)
    assert client.get(f"/employees/{employee_id}").status_code == 200
    token = _csrf(client, "/employees")
    assert client.post("/employees/99999/delete", data={"csrf_token": token}).status_code == 404
