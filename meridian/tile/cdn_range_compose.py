"""CDN-compatible Range serving composition for tile archives (offline).

Composes http_range_verify with regional publication headers without
activating tilesets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .http_range_verify import plan_range_verify_chain
from .regional_publication import plan_regional_publication


def plan_cdn_range_compose(
        *,
        release_id: str,
        region_id: str,
        archive_id: str,
        byte_length: int,
        etag: str,
        digests: Sequence[str] | None = None,
        ranges: Sequence[Mapping] | None = None,
) -> dict:
    """Plan CDN publication + HTTP Range verify for a regional archive."""
    pub = plan_regional_publication(
        release_id=release_id,
        region_id=region_id,
        digests=list(digests or ([etag] if etag else [])),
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
        "region_id": str(region_id),
        "publication": pub,
        "range_verify": ranges_plan,
        "activated": False,
        "cdn_invented": False,
        "executed": False,
        "note": (
            "CDN Range compose plan only — does not activate tilesets or "
            "invent CDN purges."
        ),
    }
