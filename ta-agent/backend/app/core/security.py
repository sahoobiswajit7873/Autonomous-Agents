"""
Security utilities: argon2 password hashing and signed session tokens.
"""

import hashlib
import hmac
import logging
import os
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError

logger = logging.getLogger(__name__)

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    """Return an argon2 hash of the given password."""
    return _ph.hash(password)


def verify_password(password: str, hash_: str) -> bool:
    """Return True if password matches hash_, False otherwise."""
    try:
        _ph.verify(hash_, password)
        return True
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# --- Session tokens ---
# Format: "{user_id}:{expiry_epoch}:{hmac}"
# HMAC uses SESSION_SECRET as the key.

SESSION_TTL_SECONDS = 86400 * 7  # 7 days


def _get_secret() -> str:
    from app.config import get_settings
    return get_settings().session_secret


def create_session_token(user_id: int) -> str:
    """Create a signed session token for the given user."""
    expiry = int(time.time()) + SESSION_TTL_SECONDS
    payload = f"{user_id}:{expiry}"
    sig = hmac.new(
        _get_secret().encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}:{sig}"


def decode_session_token(token: str) -> int | None:
    """
    Verify and decode a session token.
    Returns user_id if valid and not expired, else None.
    """
    parts = token.split(":", 2)
    if len(parts) != 3:
        return None
    user_id_str, expiry_str, sig = parts
    payload = f"{user_id_str}:{expiry_str}"
    expected_sig = hmac.new(
        _get_secret().encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        expiry = int(expiry_str)
        user_id = int(user_id_str)
    except ValueError:
        return None
    if time.time() > expiry:
        return None
    return user_id
