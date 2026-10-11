"""
URL safety validation per R5.
Blocks loopback, private, link-local, and cloud-metadata addresses
unless ALLOW_PRIVATE_TARGETS=true.
"""

import ipaddress
import logging
import socket
import urllib.parse

logger = logging.getLogger(__name__)

# Cloud metadata IPs
_BLOCKED_CIDRS = [
    ipaddress.ip_network("169.254.169.254/32"),   # AWS/GCP/Azure metadata
    ipaddress.ip_network("100.100.100.200/32"),   # Alibaba metadata
]


def _is_private_or_blocked(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.is_loopback or addr.is_private or addr.is_link_local:
        return True
    for cidr in _BLOCKED_CIDRS:
        if addr in cidr:
            return True
    return False


def validate_target_url(url: str) -> str:
    """
    Validate the target base URL per R5.
    Returns the validated URL or raises ValueError with an error code.
    """
    parsed = urllib.parse.urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL_NOT_ALLOWED: Only http and https schemes are permitted.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL_NOT_ALLOWED: URL has no hostname.")

    from app.config import get_settings
    if get_settings().allow_private_targets:
        return url

    # Resolve the hostname
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"URL_NOT_ALLOWED: Could not resolve hostname '{hostname}': {exc}") from exc

    for info in infos:
        ip = info[4][0]
        if _is_private_or_blocked(ip):
            raise ValueError(
                f"URL_NOT_ALLOWED: Host '{hostname}' resolves to a private/blocked address ({ip})."
            )

    return url
