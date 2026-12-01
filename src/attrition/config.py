"""Configuration values, read from the environment with defaults for local runs.

Nothing secret is hard-coded here. The session signing key is read in web/security.py
and is required when ATTRITION_ENV=production.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}

# SQLite database file. Overridden in tests and inside the container.
DATABASE_PATH = Path(os.getenv("ATTRITION_DB", str(BASE_DIR / "data" / "attrition.db")))

# Pretrained model artifact, produced OUTSIDE this project. When the file is absent
# the system falls back to the documented stub model, so neither the application nor
# the test suite depends on the artifact being present.
MODEL_PATH = Path(os.getenv("ATTRITION_MODEL", str(BASE_DIR / "model" / "model.json")))

# Risk bands applied to the probability returned by the model.
RISK_HIGH = float(os.getenv("ATTRITION_RISK_HIGH", "0.60"))
RISK_MEDIUM = float(os.getenv("ATTRITION_RISK_MEDIUM", "0.30"))

# Web server. Accepted security finding B104: binding to every interface is correct
# inside a container, because the process is reachable only through the port Docker
# publishes and never directly from the network.
HOST = os.getenv("ATTRITION_HOST", "0.0.0.0")  # nosec B104
PORT = int(os.getenv("ATTRITION_PORT", "8000"))

# Set to true once the system is served over HTTPS, so the session cookie is never sent
# over a plain connection. It stays false for the local HTTP run.
COOKIE_SECURE = _flag("ATTRITION_COOKIE_SECURE", "false")

# The demo records exist so the system can be reviewed immediately after first start.
SEED_DEMO_DATA = _flag("ATTRITION_SEED_DEMO", "true")
