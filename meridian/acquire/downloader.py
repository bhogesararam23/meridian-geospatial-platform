"""Streaming downloader with size caps, timeouts and re-validated redirects.

Two transports:
- `opener` (injected, used by tests): callable(url, timeout) -> (stream, headers).
  HTTPError with .headers["Location"] is treated as a redirect and re-validated.
- default: pinned-IP http.client transport. DNS is resolved ONCE by
  urlsafety.validate_url; the TCP/TLS connection goes to a validated IP while
  Host header and TLS SNI keep the original hostname — closing the
  DNS-rebinding TOCTOU window. Proxies are never used. Redirects are handled
  manually here so EVERY hop passes validate_redirect (urllib's built-in
  redirect handler is bypassed entirely).
"""
from __future__ import annotations

import hashlib
import http.client
import os
import ssl
import time
import urllib.error
import urllib.parse
from pathlib import Path
from typing import BinaryIO

from ..archive.store import IntegrityError
from .urlsafety import (UrlSafetyError, resolve_host_ips, validate_redirect,
                        validate_url)

DEFAULT_MAX_BYTES = 2 * 1024 ** 3  # 2 GiB hard cap
DEFAULT_TIMEOUT = 60.0
DEFAULT_MIN_THROUGHPUT_BPS = 1024.0  # 1 KiB/s floor over the measurement window
DEFAULT_THROUGHPUT_WINDOW_S = 30.0
MAX_REDIRECTS = 5
USER_AGENT = "meridian-acquire/0.1 (+https://github.com/bhogesararam23/meridian-geospatial-platform)"
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class DownloadError(Exception):
    pass


class DownloadTooLarge(DownloadError):
    pass


# ---------------- pinned-IP real transport ----------------

class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS to a pre-validated IP; TLS SNI/hostname verification uses the
    original hostname, not the IP literal."""

    def __init__(self, ip: str, *, server_hostname: str, port: int,
                 timeout: float):
        super().__init__(ip, port=port, timeout=timeout,
                         context=ssl.create_default_context())
        self._pinned_sni = server_hostname

    def connect(self):
        http.client.HTTPConnection.connect(self)  # raw TCP to self.host (the IP)
        self.sock = self._context.wrap_socket(
            self.sock, server_hostname=self._pinned_sni)


def _connect_pinned(ip: str, info: dict, timeout: float):
    """Single pinned-IP connection attempt. Returns (conn, response)."""
    host, port = info["host"], info["port"]
    conn: http.client.HTTPConnection
    if info["scheme"] == "https":
        conn = _PinnedHTTPSConnection(ip, server_hostname=host, port=port,
                                      timeout=timeout)
    else:
        conn = http.client.HTTPConnection(ip, port=port, timeout=timeout)
    host_header = host if port in (80, 443) else f"{host}:{port}"
    conn.request("GET", info["path"], headers={
        "Host": host_header,
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",  # we want bytes, not compressed surprises
        "Connection": "close",
    })
    resp = conn.getresponse()
    return conn, resp


def _open_pinned(info: dict, timeout: float) -> tuple:
    """Try each validated address in order. Returns (conn, response, pinned_ip).

    Caller must read response then conn.close(). Response supports .read(n),
    .status, .getheader(), .getheaders().
    """
    ips = info.get("ips") or []
    if not ips:
        raise DownloadError(f"no validated addresses for {info.get('host')!r}")
    errors: list[str] = []
    for ip in ips:
        try:
            conn, resp = _connect_pinned(ip, info, timeout)
            return conn, resp, ip
        except (OSError, ssl.SSLError, http.client.HTTPException) as e:
            errors.append(f"{ip}: {e}")
    raise DownloadError(
        f"connect failed for all {len(ips)} address(es): "
        + "; ".join(errors))


def _socket_timeout(timeout: float, deadline_mono: float | None) -> float:
    if deadline_mono is None:
        return timeout
    remaining = deadline_mono - time.monotonic()
    if remaining <= 0:
        raise DownloadError("download deadline exceeded")
    return max(0.1, min(timeout, remaining))


# ---------------- injected opener transport (tests/dev) ----------------

def urllib_opener(url: str, timeout: float) -> tuple[BinaryIO, dict]:
    """Legacy opener kept for API compat; NOT used by default transport.

    Uses an opener with redirects DISABLED so download() stays in control of
    every hop; proxies disabled to avoid independent resolution.
    """
    import urllib.request

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    class _NoProxy(urllib.request.ProxyHandler):
        def __init__(self):
            super().__init__({})

    _opener = urllib.request.build_opener(_NoRedirect(), _NoProxy())
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 — scheme/host validated upstream; SSRF-pinned IP, redirects+proxies disabled
    resp = _opener.open(req, timeout=timeout)
    headers = {k.lower(): v for k, v in resp.headers.items()}
    return resp, headers


# ---------------- shared ingest ----------------

def _ingest_stream(stream, headers: dict, archive, *, meta: dict,
                   source_url: str, final_url: str, redirects: int,
                   content_type, max_bytes: int,
                   deadline_mono: float | None = None,
                   min_throughput_bps: float = DEFAULT_MIN_THROUGHPUT_BPS,
                   throughput_window_s: float = DEFAULT_THROUGHPUT_WINDOW_S) -> dict:
    cl = headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > max_bytes:
        try:
            stream.close()
        finally:
            raise DownloadTooLarge(f"declared size {cl} exceeds cap {max_bytes}")

    tmp = archive.root / f".incoming-{os.getpid()}-{time.time_ns()}"
    h = hashlib.sha256()
    n = 0
    window_start = time.monotonic()
    window_bytes = 0
    try:
        with open(tmp, "wb") as fout:
            while True:
                now = time.monotonic()
                if deadline_mono is not None and now >= deadline_mono:
                    raise DownloadError("download deadline exceeded")
                elapsed = now - window_start
                if (min_throughput_bps > 0 and elapsed >= throughput_window_s
                        and window_bytes < min_throughput_bps * elapsed):
                    rate = window_bytes / elapsed if elapsed > 0 else 0.0
                    raise DownloadError(
                        f"throughput {rate:.1f} B/s below minimum "
                        f"{min_throughput_bps:.1f} B/s over {throughput_window_s}s window")
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                n += len(chunk)
                window_bytes += len(chunk)
                if n > max_bytes:
                    raise DownloadTooLarge(f"download exceeded cap {max_bytes}")
                h.update(chunk)
                fout.write(chunk)
            fout.flush()
            os.fsync(fout.fileno())
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    finally:
        try:
            stream.close()
        except Exception:  # noqa: S110 — best-effort stream close
            pass

    sha = h.hexdigest()
    dest = archive.blob_path(sha)
    try:
        if dest.exists():
            # dedup hit — prove existing bytes match before accepting
            if archive._hash_file(dest) != sha:
                tmp.unlink(missing_ok=True)
                raise IntegrityError(f"existing blob {sha} fails hash check")
            dedup = True
            tmp.unlink(missing_ok=True)
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, dest)
            dedup = False
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise

    ledger_meta = dict(meta or {})
    ledger_meta.update({"source_url": source_url, "final_url": final_url,
                        "redirects": redirects})
    archive._append_ledger({
        "op": "acquire", "sha256": sha, "size_bytes": n,
        "source": final_url, "deduplicated": dedup,
        "meta": ledger_meta,
    })
    return {"sha256": sha, "size_bytes": n, "deduplicated": dedup,
            "path": str(dest), "final_url": final_url, "redirects": redirects,
            "content_type": content_type}


def _read_capped(stream, headers: dict, max_bytes: int) -> bytes:
    cl = headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > max_bytes:
        try:
            stream.close()
        finally:
            raise DownloadTooLarge(f"declared size {cl} exceeds cap {max_bytes}")
    parts: list[bytes] = []
    n = 0
    try:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            n += len(chunk)
            if n > max_bytes:
                raise DownloadTooLarge(f"response exceeded cap {max_bytes}")
            parts.append(chunk)
    finally:
        try:
            stream.close()
        except Exception:  # noqa: S110 — best-effort stream close
            pass
    return b"".join(parts)


# ---------------- public API ----------------

def fetch_bytes(url: str, *, allow_http: bool = False, allow_file: bool = False,
                max_bytes: int = DEFAULT_MAX_BYTES, timeout: float = DEFAULT_TIMEOUT,
                opener=None, resolver=None) -> bytes:
    """Fetch a URL body in memory with SSRF validation and a hard size cap."""
    if resolver is None:
        resolver = resolve_host_ips
    if allow_file:
        info = validate_url(url, allow_file=True)
        fpath = Path(info["file_path"])
        if not fpath.is_file():
            raise DownloadError(f"file not found: {fpath}")
        size = fpath.stat().st_size
        if size > max_bytes:
            raise DownloadTooLarge(f"file size {size} exceeds cap {max_bytes}")
        return fpath.read_bytes()

    if opener is not None:
        return _fetch_bytes_via_opener(url, opener=opener, allow_http=allow_http,
                                       max_bytes=max_bytes, timeout=timeout,
                                       resolver=resolver)
    return _fetch_bytes_pinned(url, allow_http=allow_http, max_bytes=max_bytes,
                               timeout=timeout, resolver=resolver)


def _fetch_bytes_pinned(url: str, *, allow_http, max_bytes, timeout, resolver) -> bytes:
    current = url
    redirects = 0
    while True:
        info = validate_url(current, allow_http=allow_http, resolver=resolver)
        if info["scheme"] == "file":
            raise UrlSafetyError("file scheme requires allow_file=True")
        try:
            conn, resp, _pinned_ip = _open_pinned(info, timeout)
        except (OSError, ssl.SSLError, http.client.HTTPException) as e:
            raise DownloadError(f"connect failed for {current}: {e}") from e
        status = resp.status
        headers = {k.lower(): v for k, v in resp.getheaders()}
        if status in REDIRECT_STATUSES:
            loc = resp.getheader("Location")
            conn.close()
            if not loc:
                raise DownloadError(f"redirect without Location from {current}")
            redirects += 1
            if redirects > MAX_REDIRECTS:
                raise DownloadError(f"too many redirects (> {MAX_REDIRECTS})")
            target = urllib.parse.urljoin(current, loc)
            validate_redirect(target, allow_http=allow_http, resolver=resolver)
            current = target
            continue
        if status >= 400:
            conn.close()
            raise DownloadError(f"HTTP {status} for {current}")
        try:
            return _read_capped(resp, headers, max_bytes)
        finally:
            conn.close()


def _fetch_bytes_via_opener(url: str, *, opener, allow_http, max_bytes, timeout,
                            resolver) -> bytes:
    current = url
    redirects = 0
    while True:
        validate_url(current, allow_http=allow_http, resolver=resolver)
        try:
            stream, headers = opener(current, timeout)
        except urllib.error.HTTPError as e:
            try:
                if e.code in REDIRECT_STATUSES and e.headers.get("Location"):
                    redirects += 1
                    if redirects > MAX_REDIRECTS:
                        raise DownloadError(
                            f"too many redirects (> {MAX_REDIRECTS})") from e
                    target = urllib.parse.urljoin(current, e.headers["Location"])
                    validate_redirect(target, allow_http=allow_http,
                                      resolver=resolver)
                    current = target
                    continue
                raise DownloadError(f"HTTP {e.code} for {current}") from e
            finally:
                e.close()
        except urllib.error.URLError as e:
            raise DownloadError(f"fetch failed for {current}: {e.reason}") from e
        headers = {k.lower(): v for k, v in dict(headers).items()}
        return _read_capped(stream, headers, max_bytes)


def download(url: str, archive, *, allow_http: bool = False, allow_file: bool = False,
             max_bytes: int = DEFAULT_MAX_BYTES, timeout: float = DEFAULT_TIMEOUT,
             deadline: float | None = None,
             min_throughput_bps: float = DEFAULT_MIN_THROUGHPUT_BPS,
             throughput_window_s: float = DEFAULT_THROUGHPUT_WINDOW_S,
             opener=None, meta: dict | None = None,
             resolver=None) -> dict:
    """Download `url` into `archive` (ArchiveStore).

    Raises UrlSafetyError / DownloadError / DownloadTooLarge on failure.
    Every redirect hop is re-validated; the default transport pins the
    connection to a pre-validated IP.
    """
    if resolver is None:
        resolver = resolve_host_ips
    if allow_file:
        return _download_file(url, archive, meta=meta, max_bytes=max_bytes)

    deadline_mono = (time.monotonic() + deadline) if deadline is not None else None
    if opener is not None:
        return _download_via_opener(url, archive, opener=opener,
                                    allow_http=allow_http, max_bytes=max_bytes,
                                    timeout=timeout, deadline_mono=deadline_mono,
                                    min_throughput_bps=min_throughput_bps,
                                    throughput_window_s=throughput_window_s,
                                    meta=meta, resolver=resolver)
    return _download_pinned(url, archive, allow_http=allow_http,
                            max_bytes=max_bytes, timeout=timeout,
                            deadline_mono=deadline_mono,
                            min_throughput_bps=min_throughput_bps,
                            throughput_window_s=throughput_window_s,
                            meta=meta, resolver=resolver)


def _download_file(url: str, archive, *, meta, max_bytes: int) -> dict:
    """Offline file:// ingest — explicit opt-in only (allow_file)."""
    info = validate_url(url, allow_file=True)
    fpath = Path(info["file_path"])
    if not fpath.is_file():
        raise DownloadError(f"file not found: {fpath}")
    size = fpath.stat().st_size
    if size > max_bytes:
        raise DownloadTooLarge(f"file size {size} exceeds cap {max_bytes}")
    result = archive.put_file(fpath, meta={**(meta or {}), "source": url})
    result.update({"final_url": url, "redirects": 0,
                   "content_type": "application/octet-stream"})
    return result


def _download_pinned(url: str, archive, *, allow_http, max_bytes, timeout,
                     deadline_mono, min_throughput_bps, throughput_window_s,
                     meta, resolver) -> dict:
    current = url
    redirects = 0
    first_url = url
    while True:
        if deadline_mono is not None and time.monotonic() >= deadline_mono:
            raise DownloadError("download deadline exceeded")
        info = validate_url(current, allow_http=allow_http, resolver=resolver)
        if info["scheme"] == "file":
            raise UrlSafetyError("file scheme requires allow_file=True")
        sock_to = _socket_timeout(timeout, deadline_mono)
        conn, resp, pinned_ip = _open_pinned(info, sock_to)
        status = resp.status
        headers = {k.lower(): v for k, v in resp.getheaders()}
        if status in REDIRECT_STATUSES:
            loc = resp.getheader("Location")
            conn.close()
            if not loc:
                raise DownloadError(f"redirect without Location from {current}")
            redirects += 1
            if redirects > MAX_REDIRECTS:
                raise DownloadError(f"too many redirects (> {MAX_REDIRECTS})")
            target = urllib.parse.urljoin(current, loc)
            validate_redirect(target, allow_http=allow_http,
                              resolver=resolver)
            current = target
            continue
        if status >= 400:
            conn.close()
            raise DownloadError(f"HTTP {status} for {current}")
        ingest_meta = dict(meta or {})
        ingest_meta["pinned_ip"] = pinned_ip
        try:
            return _ingest_stream(resp, headers, archive, meta=ingest_meta,
                                  source_url=first_url, final_url=current,
                                  redirects=redirects,
                                  content_type=headers.get("content-type"),
                                  max_bytes=max_bytes,
                                  deadline_mono=deadline_mono,
                                  min_throughput_bps=min_throughput_bps,
                                  throughput_window_s=throughput_window_s)
        finally:
            conn.close()


def _download_via_opener(url: str, archive, *, opener, allow_http, max_bytes,
                         timeout, deadline_mono, min_throughput_bps,
                         throughput_window_s, meta, resolver) -> dict:
    """Injected-opener path (tests/dev). HTTPError 3xx = redirect, re-validated."""
    current = url
    redirects = 0
    first_url = url
    while True:
        if deadline_mono is not None and time.monotonic() >= deadline_mono:
            raise DownloadError("download deadline exceeded")
        validate_url(current, allow_http=allow_http, resolver=resolver)
        sock_to = _socket_timeout(timeout, deadline_mono)
        try:
            stream, headers = opener(current, sock_to)
        except urllib.error.HTTPError as e:
            try:
                if e.code in REDIRECT_STATUSES and e.headers.get("Location"):
                    redirects += 1
                    if redirects > MAX_REDIRECTS:
                        raise DownloadError(
                            f"too many redirects (> {MAX_REDIRECTS})") from e
                    target = urllib.parse.urljoin(current, e.headers["Location"])
                    validate_redirect(target, allow_http=allow_http,
                                      resolver=resolver)
                    current = target
                    continue
                raise DownloadError(f"HTTP {e.code} for {current}") from e
            finally:
                e.close()
        except urllib.error.URLError as e:
            raise DownloadError(f"fetch failed for {current}: {e.reason}") from e

        headers = {k.lower(): v for k, v in dict(headers).items()}
        # opener streams don't carry HTTP status; assume 200 on success
        return _ingest_stream(stream, headers, archive, meta=meta,
                              source_url=first_url, final_url=current,
                              redirects=redirects,
                              content_type=headers.get("content-type"),
                              max_bytes=max_bytes,
                              deadline_mono=deadline_mono,
                              min_throughput_bps=min_throughput_bps,
                              throughput_window_s=throughput_window_s)
