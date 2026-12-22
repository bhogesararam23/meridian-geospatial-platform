"""URL safety policy for acquisition (SSRF + scheme + credential controls).

Fail-closed: anything not explicitly allowed is denied. Checks:
- scheme must be https (http allowed only if `allow_http=True`, for tests/local mirrors;
  file allowed only if `allow_file=True` for offline development)
- no embedded credentials (user:pass@host)
- hostname must resolve to public IPs only — private, loopback, link-local,
  site-local (fec0::/10), multicast, reserved, and unspecified ranges denied
  (IPv4 + IPv6, incl. IPv4-mapped IPv6)
- redirects are the caller's responsibility; validate_redirect() re-checks each hop
- callers MUST connect to a returned IP (pinned) to avoid DNS-rebinding TOCTOU;
  see downloader._open_pinned()
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import unquote, urlparse


class UrlSafetyError(Exception):
    pass


ALLOWED_SCHEMES = {"https"}
OPTIONAL_SCHEMES = {"http"}
FILE_SCHEME = "file"


def _ip_is_public(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if getattr(addr, "is_site_local", False):  # fec0::/10 deprecated site-local
        return False
    if getattr(addr, "is_private", False) and not addr.is_global:
        return False
    return (addr.is_global and not addr.is_multicast
            and not addr.is_reserved and not addr.is_unspecified)


def order_host_ips(ips: list[str]) -> list[str]:
    """Deterministic connect order: IPv4 before IPv6, stable within each family."""

    def _key(ip: str) -> tuple[int, str]:
        ver: int
        try:
            ver = ipaddress.ip_address(ip).version
        except ValueError:
            ver = 99
        # IPv4 (4) sorts before IPv6 (6); unknown last.
        return (0 if ver == 4 else 1 if ver == 6 else 2, ip)

    return sorted(set(ips), key=_key)


def resolve_host_ips(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UrlSafetyError(f"DNS resolution failed for {host!r}: {e}") from e
    ips = order_host_ips([str(i[4][0]) for i in infos])
    if not ips:
        raise UrlSafetyError(f"no addresses for {host!r}")
    return ips


def validate_url(url: str, *, allow_http: bool = False, allow_file: bool = False,
                 resolver=resolve_host_ips) -> dict:
    """Validate a URL for safe fetching. Returns components or raises."""
    try:
        p = urlparse(url)
    except ValueError as e:
        raise UrlSafetyError(f"unparseable URL: {e}") from e
    schemes = set(ALLOWED_SCHEMES)
    if allow_http:
        schemes |= OPTIONAL_SCHEMES
    if allow_file:
        schemes.add(FILE_SCHEME)
    if p.scheme not in schemes:
        raise UrlSafetyError(f"scheme {p.scheme!r} not allowed")
    if p.scheme == FILE_SCHEME:
        if p.username or p.password:
            raise UrlSafetyError("credentials in URL not allowed")
        path = unquote(p.path)
        # Windows file:///D:/x -> /D:/x ; file://host/share -> UNC-ish (deny remote host)
        if p.netloc and p.netloc != "localhost":
            raise UrlSafetyError("file:// remote host not allowed")
        if len(path) > 2 and path[0] == "/" and path[2] == ":":
            path = path[1:]
        return {"scheme": "file", "host": "", "port": 0, "ips": [],
                "path": path, "file_path": path, "ip_literal": False}
    if p.username or p.password:
        raise UrlSafetyError("credentials in URL not allowed")
    if not p.hostname:
        raise UrlSafetyError("missing hostname")
    host = p.hostname
    port = p.port or (443 if p.scheme == "https" else 80)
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
    path = p.path or "/"
    if p.query:
        path += "?" + p.query
    return {"scheme": p.scheme, "host": host, "port": port,
            "ips": ips, "path": path, "ip_literal": literal}


def validate_redirect(new_url: str, *, allow_http: bool = False,
                      allow_file: bool = False, resolver=resolve_host_ips) -> dict:
    """Re-validate a redirect target — never trust a redirect blindly."""
    return validate_url(new_url, allow_http=allow_http, allow_file=allow_file,
                        resolver=resolver)
