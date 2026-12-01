"""Unit tests for password hashing (story S7)."""

import pytest

from attrition.auth import hash_password, verify_password


def test_password_is_never_stored_in_clear():
    stored = hash_password("correct-horse")
    assert "correct-horse" not in stored
    assert stored.startswith("pbkdf2_sha256$")


def test_correct_password_verifies():
    assert verify_password("correct-horse", hash_password("correct-horse"))


def test_wrong_password_is_rejected():
    assert not verify_password("wrong-password", hash_password("correct-horse"))


def test_same_password_gets_a_different_salt():
    assert hash_password("correct-horse") != hash_password("correct-horse")


def test_short_password_is_refused():
    with pytest.raises(ValueError):
        hash_password("short")


def test_corrupt_hash_does_not_crash():
    assert verify_password("anything", "not-a-hash") is False
