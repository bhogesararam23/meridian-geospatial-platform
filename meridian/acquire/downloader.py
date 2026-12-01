"""Streaming downloader with size caps, timeouts and re-validated redirects.

The transport is injectable (`opener`) so tests never touch the network.
Default opener uses urllib.request; every redirect hop is re-validated by
urlsafety.validate_redirect before following.
"""
from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from typing import BinaryIO

from .urlsafety import UrlSafetyError, validate_redirect, validate_url

DEFAULT_MAX_BYTES = 2 * 1024 ** 3  # 2 GiB hard cap
DEFAULT_TIMEOUT = 60.0
MAX_REDIRECTS = 5
USER_AGENT = "meridian-acquire/0.1 (+https://github.com/bhogesararam23/meridian-geospatial-platform)"


class DownloadError(Exception):
    pass


class DownloadTooLarge(DownloadError):
    pass


def urllib_opener(url: str, timeout: float) -> tuple[BinaryIO, dict]:
    """Open url, returning (body_stream, headers_dict). Caller must close."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    resp = urllib.request.urlopen(req, timeout=timeout)
    return resp, dict(resp.headers)


def download(url: str, archive, *, allow_http: bool = False,
             max_bytes: int = DEFAULT_MAX_BYTES, timeout: float = DEFAULT_TIMEOUT,
             opener=None, meta: dict | None = None,
             resolver=None) -> dict:
    """Download `url` into `archive` (ArchiveStore). Returns manifest-ready dict.

    Raises UrlSafetyError / DownloadError / DownloadTooLarge on failure.
    Never follows a redirect without re-validating the target.
    """
    opener = opener or urllib_opener
    current = url
    redirects = 0
    while True:
        try:
            validate_url(current, allow_http=allow_http, resolver=resolver) \
                if resolver else validate_url(current, allow_http=allow_http)
        except UrlSafetyError:
            raise
        try:
            stream, headers = opener(current, timeout)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                redirects += 1
                if redirects > MAX_REDIRECTS:
                    raise DownloadError(f"too many redirects (> {MAX_REDIRECTS})")
                target = urllib.parse.urljoin(current, e.headers["Location"])
                validate_redirect(target, allow_http=allow_http,
                                  resolver=resolver) if resolver else \
                    validate_redirect(target, allow_http=allow_http)
                current = target
                continue
            raise DownloadError(f"HTTP {e.code} for {current}") from e
        except urllib.error.URLError as e:
            raise DownloadError(f"fetch failed for {current}: {e.reason}") from e
        break

    # enforce declared size before streaming
    cl = headers.get("Content-Length") or headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > max_bytes:
        stream.close()
        raise DownloadTooLarge(f"declared size {cl} exceeds cap {max_bytes}")

    # stream into archive with a running cap (don't trust Content-Length)
    import hashlib, os, time
    tmp = archive.root / f".incoming-{os.getpid()}-{time.time_ns()}"
    h = hashlib.sha256()
    n = 0
    try:
        with open(tmp, "wb") as fout:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                n += len(chunk)
                if n > max_bytes:
                    raise DownloadTooLarge(f"download exceeded cap {max_bytes}")
                h.update(chunk)
                fout.write(chunk)
            fout.flush()
            os.fsync(fout.fileno())
    finally:
        stream.close()
    sha = h.hexdigest()
    dest = archive.blob_path(sha)
    dedup = dest.exists()
    if not dedup:
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, dest)
    else:
        tmp.unlink(missing_ok=True)
    ledger_meta = dict(meta or {})
    ledger_meta.update({"source_url": current, "redirects": redirects,
                        "content_length_header": cl})
    archive._append_ledger({
        "op": "acquire", "sha256": sha, "size_bytes": n,
        "source": current, "deduplicated": dedup,
        "http_status": getattr(stream, "status", None),
        "meta": ledger_meta,
    })
    return {"sha256": sha, "size_bytes": n, "deduplicated": dedup,
            "path": str(dest), "final_url": current, "redirects": redirects,
            "content_type": headers.get("Content-Type") or headers.get("content-type")}
