"""
Unit tests for app.core.url_safety — validate_target_url per R5.

get_settings is a lazy import inside validate_target_url, so we patch
app.config.get_settings (the module where it's defined) so lru_cache
is bypassed cleanly.
"""
import socket
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
import app.config as config_mod
import app.core.url_safety as url_safety_mod
from app.core.url_safety import validate_target_url


def _make_settings(allow_private: bool):
    class FakeSettings:
        allow_private_targets = allow_private
    return FakeSettings()


def _patch_dns(monkeypatch, ip: str):
    """Stub socket.getaddrinfo to always return the given IP."""
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (ip, port or 0))]
    monkeypatch.setattr(url_safety_mod.socket, "getaddrinfo", fake_getaddrinfo)


def _patch_settings(monkeypatch, allow_private: bool):
    """Patch at the config module level (where the lazy import resolves to)."""
    monkeypatch.setattr(config_mod, "get_settings", lambda: _make_settings(allow_private))


# ── Scheme checks ──────────────────────────────────────────────────────────────

def test_https_scheme_accepted(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "93.184.216.34")
    result = validate_target_url("https://example.com")
    assert result == "https://example.com"

def test_http_scheme_accepted(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "93.184.216.34")
    result = validate_target_url("http://example.com")
    assert result == "http://example.com"

def test_ftp_scheme_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("ftp://example.com")

def test_no_scheme_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("example.com/path")

def test_empty_url_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    with pytest.raises(ValueError):
        validate_target_url("")


# ── Private address blocking ───────────────────────────────────────────────────

def test_loopback_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "127.0.0.1")
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("http://localhost")

def test_private_192168_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "192.168.1.100")
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("http://internal.local")

def test_private_10x_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "10.0.0.1")
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("http://internal2.local")

def test_link_local_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "169.254.0.1")
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("http://linklocal.local")

def test_metadata_ip_rejected(monkeypatch):
    _patch_settings(monkeypatch, False)
    _patch_dns(monkeypatch, "169.254.169.254")
    with pytest.raises(ValueError, match="URL_NOT_ALLOWED"):
        validate_target_url("http://metadata.internal")


# ── ALLOW_PRIVATE_TARGETS=true bypass ─────────────────────────────────────────

def test_loopback_allowed_when_flag_set(monkeypatch):
    _patch_settings(monkeypatch, True)
    result = validate_target_url("http://localhost:8000")
    assert "localhost" in result

def test_private_allowed_when_flag_set(monkeypatch):
    _patch_settings(monkeypatch, True)
    result = validate_target_url("http://192.168.1.5:9000")
    assert result == "http://192.168.1.5:9000"
