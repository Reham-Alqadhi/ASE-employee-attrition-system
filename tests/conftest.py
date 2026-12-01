import pytest

from attrition import repository as repo
from attrition.db import connect, init_db
from attrition.models import ROLE_HR, ROLE_MANAGER
from attrition.predictor import StubModel
from attrition.service import AttritionService

VALID = dict(
    employee_no="E-9001", full_name="Test Employee", department="Sales", job_role="Executive",
    age=30, monthly_income=5000, years_at_company=3, job_satisfaction=3, overtime=False,
    distance_from_home=10,
)


@pytest.fixture
def conn():
    connection = connect(":memory:")
    init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def service(conn):
    return AttritionService(conn, model=StubModel())


@pytest.fixture
def hr_user(conn):
    return repo.create_user(conn, "hr", "hr-password", ROLE_HR)


@pytest.fixture
def sales_manager(conn):
    return repo.create_user(conn, "sales.manager", "manager-password", ROLE_MANAGER,
                            department="Sales")


@pytest.fixture
def valid_record():
    return dict(VALID)
