"""Create the database, the first accounts and a small demo dataset.

Run:  python -m attrition.bootstrap
"""

import sys

from . import repository as repo
from .db import connect, init_db
from .models import ROLE_HR, ROLE_MANAGER, Assessment
from .predictor import band_for, load_model

# Invented records used so the system can be reviewed the moment it starts. They are
# not real people and they are not training data: the model is trained elsewhere.
DEMO_EMPLOYEES = [
    dict(employee_no="E-1001", full_name="Rawan Al Harbi", department="Sales",
         job_role="Account Executive", age=29, monthly_income=4200, years_at_company=2,
         job_satisfaction=2, overtime=True, distance_from_home=18),
    dict(employee_no="E-1002", full_name="Faisal Al Otaibi", department="Sales",
         job_role="Sales Manager", age=44, monthly_income=11500, years_at_company=12,
         job_satisfaction=4, overtime=False, distance_from_home=5),
    dict(employee_no="E-1003", full_name="Lama Al Qahtani", department="Sales",
         job_role="Account Executive", age=25, monthly_income=3800, years_at_company=1,
         job_satisfaction=1, overtime=True, distance_from_home=32),
    dict(employee_no="E-1004", full_name="Nasser Al Dossari", department="Engineering",
         job_role="Software Engineer", age=33, monthly_income=7200, years_at_company=5,
         job_satisfaction=3, overtime=True, distance_from_home=25),
    dict(employee_no="E-1005", full_name="Hind Al Shammari", department="Engineering",
         job_role="Software Engineer", age=38, monthly_income=9000, years_at_company=9,
         job_satisfaction=4, overtime=False, distance_from_home=4),
    dict(employee_no="E-1006", full_name="Omar Al Zahrani", department="Engineering",
         job_role="Data Engineer", age=27, monthly_income=6100, years_at_company=2,
         job_satisfaction=2, overtime=True, distance_from_home=21),
    dict(employee_no="E-1007", full_name="Sara Al Mutairi", department="Engineering",
         job_role="QA Engineer", age=31, monthly_income=6800, years_at_company=4,
         job_satisfaction=3, overtime=False, distance_from_home=9),
    dict(employee_no="E-1008", full_name="Abdullah Al Ghamdi", department="Finance",
         job_role="Financial Analyst", age=35, monthly_income=8400, years_at_company=7,
         job_satisfaction=4, overtime=False, distance_from_home=6),
    dict(employee_no="E-1009", full_name="Maha Al Subaie", department="Finance",
         job_role="Accountant", age=28, monthly_income=5200, years_at_company=3,
         job_satisfaction=2, overtime=True, distance_from_home=14),
    dict(employee_no="E-1010", full_name="Yousef Al Rashid", department="Human Resources",
         job_role="HR Specialist", age=26, monthly_income=3900, years_at_company=1,
         job_satisfaction=1, overtime=True, distance_from_home=30),
    dict(employee_no="E-1011", full_name="Noura Al Anazi", department="Human Resources",
         job_role="HR Business Partner", age=41, monthly_income=10200, years_at_company=11,
         job_satisfaction=4, overtime=False, distance_from_home=7),
    dict(employee_no="E-1012", full_name="Khalid Al Juhani", department="Operations",
         job_role="Operations Supervisor", age=36, monthly_income=6600, years_at_company=6,
         job_satisfaction=3, overtime=True, distance_from_home=17),
]


def seed(conn, with_demo: bool = True, assess_demo: bool = True) -> None:
    """Create the schema, the two accounts and, optionally, the demo workforce.

    The demo records are assessed as they are created so that the first screen a
    reviewer sees contains results rather than an empty dashboard.
    """
    init_db(conn)
    if repo.get_user(conn, "hr") is None:
        repo.create_user(conn, "hr", "hr-password", ROLE_HR)
    if repo.get_user(conn, "sales.manager") is None:
        repo.create_user(conn, "sales.manager", "manager-password", ROLE_MANAGER,
                         department="Sales")
    if not with_demo:
        return

    created = []
    for record in DEMO_EMPLOYEES:
        if not repo.employee_exists(conn, record["employee_no"]):
            created.append(repo.add_employee(conn, record))

    if assess_demo and created:
        model = load_model()
        for employee in created:
            probability, factors = model.predict(employee.as_dict())
            repo.save_assessment(conn, Assessment(
                employee_id=employee.id,
                probability=probability,
                band=band_for(probability),
                model_version=model.version,
                factors=factors,
            ))


def main() -> int:
    conn = connect()
    seed(conn)
    employees = len(repo.list_employees(conn))
    print(f"database ready: {employees} employee record(s)")
    print("accounts: hr / hr-password , sales.manager / manager-password")
    return 0


if __name__ == "__main__":
    sys.exit(main())
