"""HTTP Range serving plan helpers for tile archives (CDN-compatible).

Computes byte-range responses for content-addressed tile blobs without
loading the full archive into memory. Does not activate tilesets.
"""
from __future__ import annotations

from typing import Mapping, Sequence


def parse_range_header(header: str | None, *, size: int) -> dict:
    """Parse a single ``bytes=start-end`` Range header against ``size``.

    Returns satisfiable ranges or a 416-style error payload. Only the
    first range is honoured (multi-range not implemented).
    """
    if size < 0:
        raise ValueError("size must be >= 0")
    if not header or not str(header).strip():
        return {
            "ok": True,
            "full": True,
            "status": 200,
            "start": 0,
            "end": size - 1 if size else 0,
            "length": size,
            "size": size,
        }
    h = str(header).strip()
    if not h.lower().startswith("bytes="):
        return {"ok": False, "status": 416, "error": "unit must be bytes",
                "size": size}
    spec = h.split("=", 1)[1].strip()
    if "," in spec:
        return {
            "ok": False,
            "status": 416,
            "error": "multipart ranges not supported",
            "size": size,
        }
    if "-" not in spec:
        return {"ok": False, "status": 416, "error": "malformed range",
                "size": size}
    left, right = spec.split("-", 1)
    try:
        if left == "" and right != "":
            # suffix: last N bytes
            suffix = int(right)
            if suffix <= 0:
                return {"ok": False, "status": 416, "error": "empty suffix",
                        "size": size}
            if size == 0:
                return {"ok": False, "status": 416, "error": "empty body",
                        "size": size}
            start = max(0, size - suffix)
            end = size - 1
        elif left != "" and right == "":
            start = int(left)
            end = size - 1
        else:
            start = int(left)
            end = int(right)
    except ValueError:
        return {"ok": False, "status": 416, "error": "non-integer range",
                "size": size}
    if size == 0 or start < 0 or end < start or start >= size:
        return {"ok": False, "status": 416, "error": "unsatisfiable",
                "size": size}
    end = min(end, size - 1)
    length = end - start + 1
    return {
        "ok": True,
        "full": False,
        "status": 206,
        "start": start,
        "end": end,
        "length": length,
        "size": size,
        "content_range": f"bytes {start}-{end}/{size}",
        "note": "Plan only — caller must slice the blob by these offsets",
    }


def plan_cdn_headers(
        *,
        etag: str,
        size: int,
        immutable: bool = True,
        max_age_s: int = 31536000,
) -> dict:
    """CDN-friendly response header plan for a content-addressed tile blob."""
    if size < 0:
        raise ValueError("size must be >= 0")
    cache = f"public, max-age={int(max_age_s)}"
    if immutable:
        cache += ", immutable"
    return {
        "ok": True,
        "headers": {
            "ETag": f'"{etag}"',
            "Accept-Ranges": "bytes",
            "Content-Length": str(size),
            "Cache-Control": cache,
        },
        "note": (
            "Header plan for content-addressed tile blobs — does not "
            "activate tilesets or imply CDN configuration is live."
        ),
    }
