"""
Unit tests for app.core.security — hash_password, verify_password,
create_session_token, decode_session_token.
"""
import time
import unittest.mock as mock

import pytest

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.core.security import (
    hash_password,
    verify_password,
    create_session_token,
    decode_session_token,
    SESSION_TTL_SECONDS,
)


# ── Password hashing ──────────────────────────────────────────────────────────

def test_hash_password_returns_string():
    h = hash_password("mysecret1")
    assert isinstance(h, str)
    assert len(h) > 0

def test_hash_password_not_plaintext():
    h = hash_password("mysecret1")
    assert "mysecret1" not in h

def test_verify_password_correct():
    h = hash_password("correct_password")
    assert verify_password("correct_password", h) is True

def test_verify_password_wrong():
    h = hash_password("correct_password")
    assert verify_password("wrong_password", h) is False

def test_verify_password_empty_wrong():
    h = hash_password("correct_password")
    assert verify_password("", h) is False

def test_hash_password_different_hashes():
    """Argon2 uses random salt — same password hashes differently each time."""
    h1 = hash_password("same_password")
    h2 = hash_password("same_password")
    assert h1 != h2  # different salts
    assert verify_password("same_password", h1)
    assert verify_password("same_password", h2)


# ── Session tokens ─────────────────────────────────────────────────────────────

def test_create_session_token_format():
    token = create_session_token(42)
    parts = token.split(":")
    assert len(parts) == 3
    assert parts[0] == "42"

def test_decode_session_token_valid():
    token = create_session_token(99)
    result = decode_session_token(token)
    assert result == 99

def test_decode_session_token_tampered_signature():
    token = create_session_token(1)
    parts = token.split(":")
    tampered = f"{parts[0]}:{parts[1]}:invalidsig"
    assert decode_session_token(tampered) is None

def test_decode_session_token_wrong_user_id():
    token = create_session_token(1)
    parts = token.split(":")
    # Change user_id but keep same sig — sig won't match
    tampered = f"999:{parts[1]}:{parts[2]}"
    assert decode_session_token(tampered) is None

def test_decode_session_token_expired():
    # Create token then mock time to be past expiry
    token = create_session_token(5)
    future = time.time() + SESSION_TTL_SECONDS + 100
    with mock.patch("app.core.security.time") as mock_time:
        mock_time.time.return_value = future
        result = decode_session_token(token)
    assert result is None

def test_decode_session_token_malformed_too_few_parts():
    assert decode_session_token("only:two") is None

def test_decode_session_token_malformed_non_numeric():
    assert decode_session_token("abc:def:ghi") is None

def test_decode_session_token_empty():
    assert decode_session_token("") is None
