"""Compose browser decode plans with HTTP Range verification.

Does not activate tilesets or invent decode timings.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .browser_decode_plan import plan_browser_decode_verify
from .http_range_verify import plan_range_verify_chain


def compose_browser_range(
        *,
        release_id: str,
        tileset_id: str,
        archive_id: str,
        byte_length: int,
        etag: str,
        sample_xyz: Sequence[str] | None = None,
        sample_digests: Sequence[str] | None = None,
        ranges: Sequence[Mapping] | None = None,
) -> dict:
    """Fold browser decode checklist with HTTP Range verify plan."""
    decode = plan_browser_decode_verify(
        release_id=release_id,
        tileset_id=tileset_id,
        sample_xyz=sample_xyz,
        sample_digests=sample_digests,
    )
    ranges_plan = plan_range_verify_chain(
        archive_id=archive_id,
        byte_length=byte_length,
        etag=etag,
        ranges=ranges,
        activated=False,
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "browser_decode": decode,
        "http_range": ranges_plan,
        "activated": False,
        "timings_invented": False,
        "executed": False,
        "note": (
            "Browser + Range compose only — does not activate tilesets or "
            "invent decode timings; pair with measured decode_bench."
        ),
    }
