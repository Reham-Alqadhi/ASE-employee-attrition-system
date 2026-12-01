"""Security controls for the web layer.

Everything in this module exists because of a specific risk identified in the project's
threat review. Each control is named in the documentation and covered by a test:

* Signed session cookies   - the browser cannot forge or read a session.
* CSRF tokens              - a third-party page cannot submit our forms.
* Login throttling         - password guessing is slowed to a useless rate.
* Response security headers- the browser refuses framing, sniffing and inline scripts.

Only the standard library and itsdangerous are used, so there is a small dependency
surface to audit and to patch.
"""

from __future__ import annotations

import os
import secrets
import time

from itsdangerous import BadSignature, URLSafeTimedSerializer

# ----------------------------------------------------------------- session

SESSION_COOKIE = "attrition_session"
SESSION_MAX_AGE = 60 * 60 * 8          # one working day
CSRF_FIELD = "csrf_token"


def _read_secret() -> str:
    """Return the signing secret.

    In production the secret must be supplied. A generated per-process value is only
    acceptable for a local run, and it deliberately invalidates sessions on restart
    rather than falling back to a hard-coded key that could reach a real deployment.
    """
    secret = os.getenv("ATTRITION_SECRET_KEY")
    if secret:
        return secret
    if os.getenv("ATTRITION_ENV", "development") == "production":
        raise RuntimeError("ATTRITION_SECRET_KEY must be set when ATTRITION_ENV=production")
    return secrets.token_urlsafe(32)


class SessionCodec:
    """Serialises the session payload into a signed, time-limited cookie value."""

    def __init__(self, secret: str | None = None):
        self._serializer = URLSafeTimedSerializer(secret or _read_secret(), salt="attrition")

    def dumps(self, payload: dict) -> str:
        return self._serializer.dumps(payload)

    def loads(self, token: str) -> dict | None:
        try:
            return self._serializer.loads(token, max_age=SESSION_MAX_AGE)
        except BadSignature:
            return None
        except Exception:                      # expired or malformed token
            return None


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_ok(session: dict | None, submitted: str | None) -> bool:
    """Compare the submitted token with the session token in constant time."""
    expected = (session or {}).get("csrf")
    if not expected or not submitted:
        return False
    return secrets.compare_digest(str(expected), str(submitted))


# ------------------------------------------------------------- throttling

class LoginThrottle:
    """In-memory lockout for repeated failed sign-in attempts.

    The store is per-process, which matches the single-container deployment used by this
    project. A multi-instance deployment would move this to shared storage; the interface
    would not change.
    """

    def __init__(self, max_attempts: int = 5, window_seconds: int = 300):
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.window
        kept = [t for t in self._failures.get(key, []) if t > cutoff]
        self._failures[key] = kept
        return kept

    def is_locked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.max_attempts

    def seconds_remaining(self, key: str) -> int:
        recent = self._recent(key)
        if len(recent) < self.max_attempts:
            return 0
        return max(0, int(self.window - (time.monotonic() - recent[0])))

    def record_failure(self, key: str) -> None:
        self._failures.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


# ---------------------------------------------------------------- headers

# The application serves its own CSS and a single small script, and loads nothing from
# any other origin, so the policy can be strict. 'unsafe-inline' is allowed for style
# only, because risk bars carry a computed width as an inline style attribute.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cache-Control": "no-store",
}
