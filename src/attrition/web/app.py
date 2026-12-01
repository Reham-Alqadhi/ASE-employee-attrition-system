"""Presentation layer: HTTP routes and HTML rendering.

This layer is deliberately thin. It turns an HTTP request into a call on
AttritionService and renders the result; it contains no business rules and no SQL.
Authorisation is not repeated here either - the service raises AccessDenied and this
layer only decides which page to show for it.
"""

from __future__ import annotations

import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import config
from ..db import connect, init_db
from ..errors import AccessDenied, NotFound, ValidationError
from ..explanation import explain
from ..models import EMPLOYEE_FIELDS, ROLE_HR, User
from ..service import AttritionService
from .security import (
    CSRF_FIELD,
    SECURITY_HEADERS,
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    LoginThrottle,
    SessionCodec,
    csrf_ok,
    new_csrf_token,
)

HERE = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(HERE / "templates"))

# Uploaded files are capped before they are written to disk, so a large upload cannot
# fill the container's filesystem.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_UPLOAD_SUFFIXES = {".csv", ".xlsx", ".xlsm"}

ROLE_LABELS = {"hr_staff": "HR staff", "department_manager": "Department manager"}


# --------------------------------------------------------------- helpers

def _service(request: Request) -> AttritionService:
    return AttritionService(request.state.conn)


def _session(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    return request.app.state.codec.loads(token) if token else None


def _current_user(request: Request) -> User | None:
    session = _session(request)
    if not session or "username" not in session:
        return None
    return User(
        id=session.get("id"),
        username=session["username"],
        role=session["role"],
        department=session.get("department"),
    )


def _write_session(response: Response, codec: SessionCodec, data: dict) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        codec.dumps(data),
        max_age=SESSION_MAX_AGE,
        httponly=True,                 # unreadable from JavaScript
        samesite="lax",                # not sent on cross-site form posts
        secure=config.COOKIE_SECURE,   # HTTPS-only once the system is served over TLS
        path="/",
    )


def _render(request: Request, template: str, context: dict, status: int = 200) -> Response:
    """Render a page, refreshing the session cookie so the CSRF token stays in step."""
    session = _session(request) or {}
    user = _current_user(request)
    flash = session.pop("flash", None)
    if "csrf" not in session:
        session["csrf"] = new_csrf_token()

    context = {
        "request": request,
        "user": user,
        "role_label": ROLE_LABELS.get(user.role) if user else None,
        "is_hr": bool(user and user.role == ROLE_HR),
        "csrf_token": session["csrf"],
        "flash": flash,
        **context,
    }
    response = TEMPLATES.TemplateResponse(request, template, context, status_code=status)
    if user or session:
        _write_session(response, request.app.state.codec, session)
    return response


def _redirect(request: Request, url: str, flash: tuple[str, str] | None = None) -> Response:
    """Redirect after a successful POST, optionally carrying a one-shot message."""
    session = _session(request) or {}
    if flash:
        session["flash"] = {"kind": flash[0], "text": flash[1]}
    response = RedirectResponse(url, status_code=303)
    _write_session(response, request.app.state.codec, session)
    return response


def _form_values(form) -> dict:
    return {field: (form.get(field) or "").strip() for field in EMPLOYEE_FIELDS}


# ----------------------------------------------------------- application

def create_app(database_path: Path | str | None = None) -> FastAPI:
    database_path = Path(database_path) if database_path else config.DATABASE_PATH

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        """Make sure the schema exists before the first request is served."""
        conn = connect(database_path)
        init_db(conn)
        conn.close()
        yield

    app = FastAPI(title="Employee Attrition Prediction System", docs_url=None,
                  redoc_url=None, lifespan=lifespan)
    app.state.codec = SessionCodec()
    app.state.throttle = LoginThrottle()
    app.state.database_path = database_path
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    @app.middleware("http")
    async def connection_and_headers(request: Request, call_next):
        """One database connection per request, and security headers on every response."""
        request.state.conn = connect(app.state.database_path)
        try:
            response = await call_next(request)
        finally:
            request.state.conn.close()
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response

    # ------------------------------------------------------------ guards

    def _require_login(request: Request) -> User | Response:
        user = _current_user(request)
        return user if user else RedirectResponse("/login", status_code=303)

    def _reject_csrf(request: Request, token: str | None) -> Response | None:
        if csrf_ok(_session(request), token):
            return None
        return _render(request, "message.html", {
            "page_title": "Request rejected",
            "heading": "That form could not be accepted",
            "body": "The security token did not match. Reload the page and try again.",
        }, status=403)

    # ------------------------------------------------------------- auth

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        if _current_user(request):
            return RedirectResponse("/", status_code=303)
        return _render(request, "login.html", {"page_title": "Sign in", "error": None})

    @app.post("/login", response_class=HTMLResponse)
    def login_submit(
        request: Request,
        username: str = Form(""),
        password: str = Form(""),
        csrf_token: str = Form(""),
    ):
        rejected = _reject_csrf(request, csrf_token)
        if rejected:
            return rejected

        throttle: LoginThrottle = app.state.throttle
        key = f"{username.lower()}|{request.client.host if request.client else '-'}"
        if throttle.is_locked(key):
            wait = throttle.seconds_remaining(key)
            return _render(request, "login.html", {
                "page_title": "Sign in",
                "error": f"Too many attempts. Try again in {wait} seconds.",
            }, status=429)

        user = _service(request).authenticate(username.strip(), password)
        if user is None:
            throttle.record_failure(key)
            # The same message is shown whether the account exists or not, so the page
            # cannot be used to discover valid usernames.
            return _render(request, "login.html", {
                "page_title": "Sign in",
                "error": "Those details do not match an account.",
            }, status=401)

        throttle.reset(key)
        response = RedirectResponse("/", status_code=303)
        _write_session(response, app.state.codec, {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "department": user.department,
            "csrf": new_csrf_token(),        # new token for the new session
        })
        return response

    @app.post("/logout")
    def logout(request: Request, csrf_token: str = Form("")):
        rejected = _reject_csrf(request, csrf_token)
        if rejected:
            return rejected
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    # -------------------------------------------------------- dashboard

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        service = _service(request)
        overview = service.overview(user)
        rows = overview["rows"]
        watchlist = [r for r in rows if r["band"] in ("High", "Medium")][:8]
        return _render(request, "dashboard.html", {
            "page_title": "Dashboard",
            "overview": overview,
            "watchlist": watchlist,
            "unassessed": [r for r in rows if r["band"] is None],
            "scope": service.scope(user),
        })

    # --------------------------------------------------------- employees

    @app.get("/employees", response_class=HTMLResponse)
    def employees_page(request: Request, q: str = "", band: str = ""):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        rows = _service(request).overview(user)["rows"]
        needle = q.strip().lower()
        if needle:
            rows = [r for r in rows
                    if needle in r["full_name"].lower()
                    or needle in r["employee_no"].lower()
                    or needle in r["department"].lower()]
        if band:
            rows = [r for r in rows if (r["band"] or "Not assessed") == band]
        return _render(request, "employees.html", {
            "page_title": "Employees",
            "rows": rows,
            "q": q,
            "band": band,
        })

    @app.get("/employees/new", response_class=HTMLResponse)
    def employee_new(request: Request):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        if user.role != ROLE_HR:
            return _forbidden(request, "Only HR staff may add employee records.")
        return _render(request, "employee_form.html", {
            "page_title": "Add employee",
            "mode": "new",
            "values": {f: "" for f in EMPLOYEE_FIELDS},
            "errors": {},
        })

    @app.post("/employees/new", response_class=HTMLResponse)
    async def employee_create(request: Request):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        form = await request.form()
        rejected = _reject_csrf(request, form.get(CSRF_FIELD))
        if rejected:
            return rejected
        values = _form_values(form)
        try:
            employee = _service(request).add_employee(user, values)
        except ValidationError as exc:
            return _render(request, "employee_form.html", {
                "page_title": "Add employee",
                "mode": "new",
                "values": values,
                "errors": exc.errors,
            }, status=400)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        return _redirect(request, f"/employees/{employee.id}",
                         ("ok", f"{employee.full_name} was added."))

    @app.get("/employees/{employee_id}/edit", response_class=HTMLResponse)
    def employee_edit(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        if user.role != ROLE_HR:
            return _forbidden(request, "Only HR staff may change employee records.")
        try:
            employee = _service(request).get_employee(user, employee_id)
        except NotFound:
            return _not_found(request)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        values = {f: str(getattr(employee, f)) for f in EMPLOYEE_FIELDS}
        values["overtime"] = "yes" if employee.overtime else "no"
        return _render(request, "employee_form.html", {
            "page_title": f"Edit {employee.full_name}",
            "mode": "edit",
            "employee": employee,
            "values": values,
            "errors": {},
        })

    @app.post("/employees/{employee_id}/edit", response_class=HTMLResponse)
    async def employee_update(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        form = await request.form()
        rejected = _reject_csrf(request, form.get(CSRF_FIELD))
        if rejected:
            return rejected
        values = _form_values(form)
        try:
            _service(request).update_employee(user, employee_id, values)
        except ValidationError as exc:
            return _render(request, "employee_form.html", {
                "page_title": "Edit employee",
                "mode": "edit",
                "values": values,
                "errors": exc.errors,
            }, status=400)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        except NotFound:
            return _not_found(request)
        return _redirect(request, f"/employees/{employee_id}", ("ok", "The record was updated."))

    @app.get("/employees/{employee_id}/delete", response_class=HTMLResponse)
    def employee_delete_confirm(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        if user.role != ROLE_HR:
            return _forbidden(request, "Only HR staff may delete employee records.")
        service = _service(request)
        try:
            employee = service.get_employee(user, employee_id)
            history = service.history(user, employee_id)
            follow_ups = service.follow_ups(user, employee_id)
        except NotFound:
            return _not_found(request)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        return _render(request, "employee_delete.html", {
            "page_title": f"Delete {employee.full_name}",
            "employee": employee,
            "assessment_count": len(history),
            "follow_up_count": len(follow_ups),
        })

    @app.post("/employees/{employee_id}/delete")
    async def employee_delete(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        form = await request.form()
        rejected = _reject_csrf(request, form.get(CSRF_FIELD))
        if rejected:
            return rejected
        try:
            employee = _service(request).delete_employee(user, employee_id)
        except NotFound:
            return _not_found(request)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        return _redirect(request, "/employees",
                         ("ok", f"{employee.full_name} was deleted, with the assessments and "
                                f"follow-up actions of that employee."))

    @app.get("/employees/{employee_id}", response_class=HTMLResponse)
    def employee_detail(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        service = _service(request)
        try:
            employee = service.get_employee(user, employee_id)
            history = service.history(user, employee_id)
            follow_ups = service.follow_ups(user, employee_id)
        except NotFound:
            return _not_found(request)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        latest = history[0] if history else None
        return _render(request, "employee_detail.html", {
            "page_title": employee.full_name,
            "employee": employee,
            "latest": latest,
            "reading": explain(latest.factors, latest.band) if latest else "",
            "recommendations": service.recommendations(latest) if latest else [],
            "history": history,
            "follow_ups": follow_ups,
        })

    @app.post("/employees/{employee_id}/assess")
    async def employee_assess(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        form = await request.form()
        rejected = _reject_csrf(request, form.get(CSRF_FIELD))
        if rejected:
            return rejected
        try:
            assessment = _service(request).assess(user, employee_id)
        except NotFound:
            return _not_found(request)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        return _redirect(request, f"/employees/{employee_id}",
                         ("ok", f"Risk assessed: {assessment.band.lower()} risk."))

    @app.post("/employees/{employee_id}/follow-up")
    async def employee_follow_up(request: Request, employee_id: int):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        form = await request.form()
        rejected = _reject_csrf(request, form.get(CSRF_FIELD))
        if rejected:
            return rejected
        try:
            _service(request).record_follow_up(user, employee_id, form.get("action", ""))
        except ValidationError:
            return _redirect(request, f"/employees/{employee_id}",
                             ("error", "Write what was done before saving the action."))
        except NotFound:
            return _not_found(request)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        return _redirect(request, f"/employees/{employee_id}", ("ok", "The action was recorded."))

    # ------------------------------------------------------------ import

    @app.get("/import", response_class=HTMLResponse)
    def import_page(request: Request):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        if user.role != ROLE_HR:
            return _forbidden(request, "Only HR staff may import employee data.")
        return _render(request, "import.html", {"page_title": "Import data", "report": None,
                                                "error": None})

    @app.post("/import", response_class=HTMLResponse)
    async def import_submit(request: Request, file: UploadFile | None = None,
                            csrf_token: str = Form("")):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        rejected = _reject_csrf(request, csrf_token)
        if rejected:
            return rejected

        def page(error=None, report=None, status=200):
            return _render(request, "import.html", {
                "page_title": "Import data", "report": report, "error": error,
            }, status=status)

        if file is None or not file.filename:
            return page(error="Choose a file first.", status=400)
        suffix = Path(file.filename).suffix.lower()
        if suffix not in ALLOWED_UPLOAD_SUFFIXES:
            return page(error="Only .csv and .xlsx files can be imported.", status=400)

        # The upload is streamed to a temporary file with a size ceiling, so neither the
        # filename nor the size of the upload is under the caller's control on disk.
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / f"upload{suffix}"
            written = 0
            with target.open("wb") as handle:
                while chunk := await file.read(64 * 1024):
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        return page(error="That file is larger than the 5 MB limit.",
                                    status=413)
                    handle.write(chunk)
            try:
                report = _service(request).import_file(user, target)
            except ValidationError as exc:
                return page(error="The file is missing required columns: "
                                  + ", ".join(sorted(exc.errors)), status=400)
            except AccessDenied as exc:
                return _forbidden(request, str(exc))
            except Exception:
                return page(error="That file could not be read as a spreadsheet.", status=400)
        return page(report=report)

    # ---------------------------------------------------------------- accounts
    def _accounts_page(request: Request, user, values: dict, errors: dict, status: int = 200):
        service = _service(request)
        return _render(request, "users.html", {
            "page_title": "Accounts",
            "accounts": service.list_accounts(user),
            "departments": service.departments(user),
            "values": values,
            "errors": errors,
        }, status=status)

    @app.get("/users", response_class=HTMLResponse)
    def users_page(request: Request):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        if user.role != ROLE_HR:
            return _forbidden(request, "Only HR staff may manage accounts.")
        return _accounts_page(request, user, {"username": "", "department": ""}, {})

    @app.post("/users", response_class=HTMLResponse)
    async def users_create(request: Request):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        form = await request.form()
        rejected = _reject_csrf(request, form.get(CSRF_FIELD))
        if rejected:
            return rejected
        values = {"username": (form.get("username") or "").strip(),
                  "department": (form.get("department") or "").strip()}
        try:
            created = _service(request).create_manager_account(
                user, values["username"], form.get("password") or "",
                form.get("confirm") or "", values["department"])
        except ValidationError as exc:
            return _accounts_page(request, user, values, exc.errors, status=400)
        except AccessDenied as exc:
            return _forbidden(request, str(exc))
        return _redirect(request, "/users",
                         ("ok", f"Manager account {created.username} was created for "
                                f"{created.department}."))

    # ------------------------------------------------------------ export

    @app.get("/export/risk-report.csv")
    def export_risk_report(request: Request):
        """Download the risk report. Scope follows the role, as it does on screen."""
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        body = _service(request).export_risk_report(user)
        return Response(body, media_type="text/csv; charset=utf-8", headers={
            "Content-Disposition": 'attachment; filename="attrition-risk-report.csv"'})

    # ---------------------------------------------------------- insights

    @app.get("/insights", response_class=HTMLResponse)
    def insights(request: Request, dimension: str = "department"):
        user = _require_login(request)
        if isinstance(user, Response):
            return user
        if dimension not in ("department", "job_role"):
            dimension = "department"
        groups = _service(request).group_insight(user, dimension)
        return _render(request, "insights.html", {
            "page_title": "Insights",
            "dimension": dimension,
            "groups": groups,
            "widest": max((g["average_probability"] or 0) for g in groups) if groups else 0,
        })

    # ------------------------------------------------------------ system

    @app.get("/health")
    def health(request: Request):
        """Liveness probe used by Docker and by the CI smoke test."""
        request.state.conn.execute("SELECT 1")
        return {"status": "ok"}

    # ------------------------------------------------------- error pages

    def _forbidden(request: Request, detail: str) -> Response:
        return _render(request, "message.html", {
            "page_title": "Not permitted",
            "heading": "You cannot open this",
            "body": detail,
        }, status=403)

    def _not_found(request: Request) -> Response:
        return _render(request, "message.html", {
            "page_title": "Not found",
            "heading": "That record does not exist",
            "body": "It may have been removed. Go back to the employee list and try again.",
        }, status=404)

    return app


def _check_data_directory() -> None:
    """Fail with an instruction rather than a traceback when the data folder is not ours.

    The container runs as an unprivileged user. A Docker volume created by an earlier
    version of this image may still be owned by root, in which case SQLite cannot create
    the database and the container restarts forever with no useful message.
    """
    folder = config.DATABASE_PATH.parent
    problem = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-check"
        probe.touch()
        probe.unlink()
    except OSError as exc:
        problem = f"the data directory {folder} cannot be written to: {exc}"

    # The directory can be writable while an existing database file is not. SQLite
    # reports both as "attempt to write a readonly database", so both are checked here.
    if problem is None and config.DATABASE_PATH.exists():
        if not os.access(config.DATABASE_PATH, os.W_OK):
            problem = f"the database file {config.DATABASE_PATH} is not writable"

    if problem:
        raise SystemExit(
            f"\nThe system cannot start: {problem}\n\n"
            "This usually means the Docker volume was created by an earlier version of\n"
            "this image and still belongs to root, while the container now runs as an\n"
            "unprivileged user. Removing the volume lets a new one be created with the\n"
            "right ownership. The demo data is recreated on the next start:\n\n"
            "    docker compose down -v\n"
            "    docker compose up -d --build\n\n"
            "This does not affect Gitea, which is a separate Compose project.\n"
        )


def _ensure_seeded() -> None:
    """Create the schema, the two accounts and the demo records on first start."""
    from ..bootstrap import seed

    _check_data_directory()
    conn = connect()
    try:
        seed(conn, with_demo=config.SEED_DEMO_DATA)
    finally:
        conn.close()


app = create_app()


def main() -> int:                                     # pragma: no cover - entry point
    import uvicorn

    _ensure_seeded()
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="info")
    return 0


if __name__ == "__main__":                             # pragma: no cover
    raise SystemExit(main())


__all__ = ["app", "create_app", "main"]
