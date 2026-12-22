"""HTTP Range serving verification planning for tile archives.

Composes ``http_range_plan`` helpers without activating tilesets or
inventing CDN behaviour.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .http_range_plan import parse_range_header, plan_cdn_headers


def plan_range_verify_chain(
        *,
        archive_id: str,
        byte_length: int,
        etag: str,
        ranges: Sequence[Mapping] | None = None,
        activated: bool = False,
) -> dict:
    """Plan Range GET verification steps for a tile archive.

    Never activates tilesets. ``activated`` must stay false for Meridian
    unapproved tilesets.
    """
    if activated:
        return {
            "ok": False,
            "reason": "activation_forbidden",
            "archive_id": str(archive_id),
            "activated": False,
            "executed": False,
            "note": (
                "HTTP Range verify refuses activated=True — unapproved "
                "tilesets must not be served."
            ),
        }
    if byte_length < 0:
        raise ValueError("byte_length must be >= 0")
    headers = plan_cdn_headers(etag=str(etag), size=int(byte_length))
    reqs = []
    for raw in ranges or [{"start": 0, "end": min(1023, max(0, byte_length - 1))}]:
        if not isinstance(raw, Mapping):
            continue
        start = int(raw.get("start") or 0)
        end = raw.get("end")
        if end is None:
            header = f"bytes={start}-"
        else:
            header = f"bytes={start}-{int(end)}"
        parsed = parse_range_header(header, size=int(byte_length))
        reqs.append({
            "range_header": header,
            "parsed": parsed,
            "expected_status": parsed.get("status"),
            "executed": False,
            "bytes_verified": False,
        })
    return {
        "ok": True,
        "archive_id": str(archive_id),
        "byte_length": int(byte_length),
        "cdn_headers": headers,
        "range_requests": reqs,
        "range_request_count": len(reqs),
        "activated": False,
        "cdn_invented": False,
        "executed": False,
        "note": (
            "HTTP Range verify plan only — does not activate tilesets or "
            "invent CDN behaviour; pair with verify_chain for archive "
            "integrity."
        ),
    }
