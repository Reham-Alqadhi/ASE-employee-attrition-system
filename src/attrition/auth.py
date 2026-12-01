"""Authentication helpers (user story S7).

Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a per-user salt. Only the standard
library is used, so the system has no cryptography dependency to install or audit.
"""

import hashlib
import hmac
import os

ITERATIONS = 240_000
ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str, salt: bytes | None = None) -> str:
    if not password or len(password) < 8:
        raise ValueError("password must be at least 8 characters long")
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
        )
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)
