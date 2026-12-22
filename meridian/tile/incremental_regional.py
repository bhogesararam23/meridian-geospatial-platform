"""Incremental regional tile rebuild composition (offline).

Composes incremental_rebuild with regional_publication without activating
tilesets.
"""
from __future__ import annotations

from collections.abc import Sequence

from .incremental_rebuild import plan_incremental_rebuild
from .regional_publication import plan_regional_publication


def plan_incremental_regional(
        *,
        release_id: str,
        region_id: str,
        base_zoom: int,
        min_zoom: int,
        max_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        previous_region_ids: Sequence[str],
        dirty_region_ids: Sequence[str] | None = None,
        digests: Sequence[str] | None = None,
) -> dict:
    """Plan dirty-region rebuild then region-scoped CAS publication."""
    rebuild = plan_incremental_rebuild(
        base_zoom=base_zoom,
        min_zoom=min_zoom,
        max_zoom=max_zoom,
        west=west,
        south=south,
        east=east,
        north=north,
        previous_region_ids=previous_region_ids,
        dirty_region_ids=dirty_region_ids,
    )
    pub = plan_regional_publication(
        release_id=release_id,
        region_id=region_id,
        digests=list(digests or []),
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "region_id": str(region_id),
        "rebuild": rebuild,
        "publication": pub,
        "activated": False,
        "executed": False,
        "digests_invented": False,
        "encode_sequential": True,
        "note": (
            "Incremental regional tile plan only — does not activate "
            "tilesets or invent digests; production encode stays sequential."
        ),
    }
