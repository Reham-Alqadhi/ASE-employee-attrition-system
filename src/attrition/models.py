"""Domain records. Dataclasses keep the domain independent of the database."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

ROLE_HR = "hr_staff"
ROLE_MANAGER = "department_manager"
ROLES = (ROLE_HR, ROLE_MANAGER)

RISK_BANDS = ("Low", "Medium", "High")

EMPLOYEE_FIELDS = (
    "employee_no",
    "full_name",
    "department",
    "job_role",
    "age",
    "monthly_income",
    "years_at_company",
    "job_satisfaction",
    "overtime",
    "distance_from_home",
)


def utc_now() -> datetime:
    """Timezone-aware current time (datetime.utcnow() is deprecated in 3.12)."""
    return datetime.now(timezone.utc)


@dataclass
class Employee:
    employee_no: str
    full_name: str
    department: str
    job_role: str
    age: int
    monthly_income: float
    years_at_company: float
    job_satisfaction: int
    overtime: bool
    distance_from_home: float
    id: int | None = None

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class User:
    username: str
    role: str
    department: str | None = None
    id: int | None = None


@dataclass
class Factor:
    name: str
    direction: str
    weight: float

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Assessment:
    employee_id: int
    probability: float
    band: str
    model_version: str
    factors: list[Factor] = field(default_factory=list)
    created_at: datetime = field(default_factory=utc_now)
    id: int | None = None


@dataclass
class FollowUp:
    employee_id: int
    action: str
    author: str
    created_at: datetime = field(default_factory=utc_now)
    id: int | None = None
