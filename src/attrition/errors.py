"""Application level exceptions."""


class AttritionError(Exception):
    """Base class for all errors raised by this system."""


class ValidationError(AttritionError):
    """Raised when an employee record does not satisfy the validation rules."""

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("; ".join(f"{k}: {v}" for k, v in sorted(errors.items())))


class AccessDenied(AttritionError):
    """Raised when a user tries to reach data outside their permitted scope."""


class NotFound(AttritionError):
    """Raised when a requested record does not exist."""
