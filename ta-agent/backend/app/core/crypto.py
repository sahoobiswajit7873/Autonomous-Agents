"""
Fernet symmetric encryption/decryption for storing test credentials.
Key is read from APP_SECRET_KEY environment variable.
"""

import logging
from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


def _get_fernet() -> Fernet:
    from app.config import get_settings
    key = get_settings().app_secret_key
    if not key:
        raise RuntimeError("APP_SECRET_KEY is not set. Cannot encrypt/decrypt credentials.")
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt(plaintext: str) -> bytes:
    """Encrypt a string and return ciphertext bytes."""
    return _get_fernet().encrypt(plaintext.encode())


def decrypt(ciphertext: bytes) -> str:
    """Decrypt ciphertext bytes and return plaintext string."""
    try:
        return _get_fernet().decrypt(ciphertext).decode()
    except InvalidToken as exc:
        raise ValueError("Decryption failed: invalid token or wrong key.") from exc
