"""Adapter to the attrition prediction model (user stories S4 and S6).

The model is trained OUTSIDE this project and is therefore treated here as an external
component reached through one narrow interface:

    predict(record) -> (probability, [Factor, ...]), plus a model_version string.

Two implementations satisfy that interface:

* FileModel  - loads the model artifact exported by the data-science work. The artifact is a
               JSON file holding an intercept and one weight per feature, which is what a
               logistic attrition model exports. No training happens here.
* StubModel  - a documented, deterministic fallback used when no artifact is present, so the
               application, the test suite and the CI pipeline never depend on the artifact.

Swapping one for the other changes nothing else in the system; that is the point of the
adapter. The factors returned with every probability are the per-feature contributions
reported by the model, which the interface requires it to expose.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from . import config
from .models import Factor

# Feature contract agreed with the data-science work. Changing it is a breaking change.
FEATURES = (
    "age",
    "monthly_income",
    "years_at_company",
    "job_satisfaction",
    "overtime",
    "distance_from_home",
)

READABLE = {
    "age": "Age",
    "monthly_income": "Monthly income",
    "years_at_company": "Years at company",
    "job_satisfaction": "Job satisfaction",
    "overtime": "Overtime",
    "distance_from_home": "Distance from home",
}

# Reference values used to centre each feature before weighting, so that a contribution
# expresses "compared with a typical employee" rather than an absolute magnitude.
REFERENCE = {
    "age": 37.0,
    "monthly_income": 6500.0,
    "years_at_company": 7.0,
    "job_satisfaction": 3.0,
    "overtime": 0.0,
    "distance_from_home": 9.0,
}

SCALE = {
    "age": 10.0,
    "monthly_income": 5000.0,
    "years_at_company": 5.0,
    "job_satisfaction": 1.0,
    "overtime": 1.0,
    "distance_from_home": 10.0,
}

STUB_WEIGHTS = {
    "age": -0.16,
    "monthly_income": -0.36,
    "years_at_company": -0.25,
    "job_satisfaction": -0.32,
    "overtime": 0.50,
    "distance_from_home": 0.18,
}
STUB_INTERCEPT = -0.90


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _numeric(record: dict) -> dict[str, float]:
    values = {}
    for name in FEATURES:
        raw = record[name]
        if name == "overtime":
            values[name] = 1.0 if bool(raw) else 0.0
        else:
            values[name] = float(raw)
    return values


class _LinearModel:
    """Shared scoring logic for both implementations."""

    version = "stub-1.0"

    def __init__(self, weights: dict[str, float], intercept: float, version: str):
        missing = set(FEATURES) - set(weights)
        if missing:
            raise ValueError(f"model is missing weights for: {sorted(missing)}")
        self.weights = weights
        self.intercept = intercept
        self.version = version

    def predict(self, record: dict) -> tuple[float, list[Factor]]:
        values = _numeric(record)
        contributions: dict[str, float] = {}
        total = self.intercept
        for name in FEATURES:
            centred = (values[name] - REFERENCE[name]) / SCALE[name]
            contribution = self.weights[name] * centred
            contributions[name] = contribution
            total += contribution

        probability = _sigmoid(total)
        ranked = sorted(contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)
        factors = [
            Factor(
                name=READABLE[name],
                direction="increases" if value > 0 else "decreases",
                weight=round(abs(value), 4),
            )
            for name, value in ranked
            if abs(value) > 1e-9
        ]
        return round(probability, 4), factors[:5]


class StubModel(_LinearModel):
    """Fallback used when the trained artifact is not available."""

    def __init__(self):
        super().__init__(dict(STUB_WEIGHTS), STUB_INTERCEPT, "stub-1.0")


class FileModel(_LinearModel):
    """Loads the artifact exported by the data-science work."""

    def __init__(self, path: Path):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        super().__init__(
            {k: float(v) for k, v in payload["weights"].items()},
            float(payload.get("intercept", 0.0)),
            str(payload.get("version", "file-model")),
        )


def load_model(path: Path | None = None) -> _LinearModel:
    """Return the trained model if its artifact exists, otherwise the documented stub."""
    path = Path(path) if path else config.MODEL_PATH
    if path.exists():
        return FileModel(path)
    return StubModel()


def band_for(probability: float) -> str:
    if probability >= config.RISK_HIGH:
        return "High"
    if probability >= config.RISK_MEDIUM:
        return "Medium"
    return "Low"
