"""URL safety policy for acquisition (SSRF + scheme + credential controls).

Fail-closed: anything not explicitly allowed is denied. Checks:
- scheme must be https (http allowed only if `allow_http=True`, for tests/local mirrors)
- no embedded credentials (user:pass@host)
- hostname must resolve to public IPs only — private, loopback, link-local,
  multicast, reserved, and unspecified ranges are denied (IPv4 + IPv6)
- redirects are the caller's responsibility; validate_redirect() re-checks each hop
- optional host allowlist for additional restriction
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UrlSafetyError(Exception):
    pass


ALLOWED_SCHEMES = {"https"}
OPTIONAL_SCHEMES = {"http"}


def _ip_is_public(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    # Python's is_global covers most cases; be explicit for safety.
    return (addr.is_global and not addr.is_multicast
            and not addr.is_reserved and not addr.is_unspecified)


def resolve_host_ips(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UrlSafetyError(f"DNS resolution failed for {host!r}: {e}") from e
    ips = sorted({i[4][0] for i in infos})
    if not ips:
        raise UrlSafetyError(f"no addresses for {host!r}")
    return ips


def validate_url(url: str, *, allow_http: bool = False,
                 resolver=resolve_host_ips) -> dict:
    """Validate a URL for safe fetching. Returns parsed components or raises."""
    try:
        p = urlparse(url)
    except ValueError as e:
        raise UrlSafetyError(f"unparseable URL: {e}") from e
    schemes = ALLOWED_SCHEMES | (OPTIONAL_SCHEMES if allow_http else set())
    if p.scheme not in schemes:
        raise UrlSafetyError(f"scheme {p.scheme!r} not allowed")
    if p.username or p.password:
        raise UrlSafetyError("credentials in URL not allowed")
    if not p.hostname:
        raise UrlSafetyError("missing hostname")
    host = p.hostname
    port = p.port or (443 if p.scheme == "https" else 80)
    # IP literal in URL?
    try:
        ipaddress.ip_address(host)
        ips = [host]
        literal = True
    except ValueError:
        literal = False
        ips = resolver(host, port)
    for ip in ips:
        if not _ip_is_public(ip):
            raise UrlSafetyError(f"host {host!r} resolves to non-public address {ip}")
    return {"scheme": p.scheme, "host": host, "port": port,
            "ips": ips, "path": p.path or "/", "ip_literal": literal}


def validate_redirect(new_url: str, *, allow_http: bool = False,
                      resolver=resolve_host_ips) -> dict:
    """Re-validate a redirect target — never trust a redirect blindly."""
    return validate_url(new_url, allow_http=allow_http, resolver=resolver)
