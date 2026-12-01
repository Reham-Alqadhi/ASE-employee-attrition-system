"""Retention recommendations (user story S8).

The suggestions are produced by a documented rule set linked to the factors the model
reports for that employee. No text is invented at run time: every rule is listed here and
is covered by a unit test.
"""

from .models import Factor

RULES: dict[str, str] = {
    "Overtime": "Review the employee's overtime load and redistribute work within the team.",
    "Job satisfaction": "Hold a one-to-one meeting to identify the causes of low satisfaction.",
    "Monthly income": "Review the compensation of this role against the internal salary band.",
    "Years at company": "Discuss a development or progression plan for the coming year.",
    "Distance from home": "Consider flexible or hybrid working arrangements where the role allows.",
    "Age": "Review the career path offered to this employee group.",
}

MAX_SUGGESTIONS = 3


def recommend(factors: list[Factor], band: str) -> list[str]:
    """Return suggestions for the factors that increase the risk, strongest first.

    Low-risk employees receive no suggestions: acting on them would waste attention that
    belongs to the employees actually at risk.
    """
    if band == "Low":
        return []
    increasing = [f for f in factors if f.direction == "increases"]
    increasing.sort(key=lambda f: f.weight, reverse=True)
    out = [RULES[f.name] for f in increasing if f.name in RULES]
    return out[:MAX_SUGGESTIONS]
