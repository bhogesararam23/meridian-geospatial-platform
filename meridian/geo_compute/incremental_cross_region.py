"""Incremental recompute scoped by cross-region query selection (offline).

Composes incremental_locality with cross_region_query so dirty work stays
partitioned — without loading a planet into RAM or inventing dirty sets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .cross_region_query import plan_cross_region_query
from .incremental_locality import plan_incremental_locality


def plan_incremental_cross_region(
        *,
        previous_region_ids: Sequence[str],
        base_zoom: int,
        dirty_region_ids: Sequence[str] | None = None,
        west: float | None = None,
        south: float | None = None,
        east: float | None = None,
        north: float | None = None,
        region_results: Sequence[Mapping] | None = None,
        region_digests: Mapping[str, Sequence[str]] | None = None,
        workers: Sequence[Mapping] | None = None,
        max_regions: int = 4096,
) -> dict:
    """Plan incremental recompute over a cross-region selection."""
    query = plan_cross_region_query(
        base_zoom=base_zoom,
        west=west,
        south=south,
        east=east,
        north=north,
        region_results=region_results,
        max_regions=max_regions,
    )
    change_bbox = None
    if None not in (west, south, east, north):
        change_bbox = [float(west), float(south), float(east), float(north)]
    incr = plan_incremental_locality(
        previous_region_ids=previous_region_ids,
        dirty_region_ids=dirty_region_ids,
        change_bbox=change_bbox,
        base_zoom=base_zoom,
        region_digests=region_digests,
        workers=workers,
        max_regions=max_regions,
    )
    return {
        "ok": True,
        "query": query,
        "incremental_locality": incr,
        "executed": False,
        "global_in_ram": False,
        "dirty_invented": False,
        "h3_replaced_xyz": False,
        "note": (
            "Incremental cross-region plan only — XYZ retained; never "
            "materializes a planet in one process."
        ),
    }
