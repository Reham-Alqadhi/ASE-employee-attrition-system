"""Plain-language reading of a prediction (user story S6).

The sentence names the factor pulling the result up and the one holding it down.
"""

from .models import Factor


def explain(factors: list[Factor], band: str) -> str:
    """Return one sentence that reads the result back to the user in plain words.

    The sentence names the factor pulling the result up and the factor holding it
    down, which is the question an HR user asks first when they see a number.
    """
    up = [f for f in factors if f.direction == "increases"]
    down = [f for f in factors if f.direction == "decreases"]
    if not factors:
        return "The model reported no factor strong enough to explain this result."

    if up and down:
        return (f"{up[0].name} is raising this result, while {down[0].name.lower()} "
                f"is holding it down.")
    if up:
        names = up[0].name if len(up) == 1 else f"{up[0].name} and {up[1].name.lower()}"
        verb = "is" if len(up) == 1 else "are"
        return f"{names} {verb} raising this result, and nothing is offsetting it."
    names = down[0].name if len(down) == 1 else f"{down[0].name} and {down[1].name.lower()}"
    verb = "is" if len(down) == 1 else "are"
    return f"{names} {verb} keeping this result low; no factor is pushing it up."
