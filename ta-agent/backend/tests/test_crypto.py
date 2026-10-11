"""
Unit tests for app.core.crypto — encrypt, decrypt.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from cryptography.fernet import Fernet

from app.core.crypto import encrypt, decrypt


def test_encrypt_returns_bytes():
    result = encrypt("hello")
    assert isinstance(result, bytes)

def test_roundtrip():
    plaintext = "super secret credentials"
    assert decrypt(encrypt(plaintext)) == plaintext

def test_roundtrip_unicode():
    plaintext = "pässwörd 日本語"
    assert decrypt(encrypt(plaintext)) == plaintext

def test_encrypt_different_each_call():
    """Fernet uses a random IV so two encryptions of the same text differ."""
    c1 = encrypt("same text")
    c2 = encrypt("same text")
    assert c1 != c2  # different IVs
    # but both decrypt to same plaintext
    assert decrypt(c1) == decrypt(c2) == "same text"

def test_decrypt_wrong_key_raises(monkeypatch):
    ciphertext = encrypt("secret")
    wrong_key = Fernet.generate_key().decode()

    # get_settings is a lazy import inside _get_fernet(); patch at app.config level
    import app.config as config_mod
    class FakeSettings:
        app_secret_key = wrong_key

    monkeypatch.setattr(config_mod, "get_settings", lambda: FakeSettings())
    with pytest.raises(ValueError, match="Decryption failed"):
        decrypt(ciphertext)

def test_decrypt_garbage_raises():
    with pytest.raises(Exception):
        decrypt(b"this is not valid fernet ciphertext")
