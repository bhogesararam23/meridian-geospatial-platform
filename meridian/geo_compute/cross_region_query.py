"""Cross-region query planning with capped aggregation (offline).

Selects XYZ regions for a bbox/point then aggregates caller-supplied
per-region cards without loading global payloads into RAM.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .cross_region import regions_for_bbox, regions_for_point
from .cross_region_aggregate import aggregate_region_results


def plan_cross_region_query(
        *,
        base_zoom: int,
        west: float | None = None,
        south: float | None = None,
        east: float | None = None,
        north: float | None = None,
        lon: float | None = None,
        lat: float | None = None,
        region_results: Sequence[Mapping] | None = None,
        max_regions: int = 4096,
) -> dict:
    """Plan which XYZ regions to query and optionally aggregate results."""
    if lon is not None and lat is not None:
        selection = regions_for_point(
            base_zoom=base_zoom,
            lon=float(lon),
            lat=float(lat),
        )
    elif None not in (west, south, east, north):
        selection = regions_for_bbox(
            base_zoom=base_zoom,
            west=float(west),
            south=float(south),
            east=float(east),
            north=float(north),
            max_regions=max_regions,
        )
    else:
        raise ValueError("provide point (lon,lat) or bbox (west,south,east,north)")

    agg = None
    if region_results is not None:
        agg = aggregate_region_results(
            region_results,
            max_regions=max_regions,
        )
    return {
        "ok": True,
        "selection": selection,
        "selected_count": int(selection.get("region_count") or 0),
        "aggregate": agg,
        "executed": False,
        "global_in_ram": False,
        "note": (
            "Cross-region query plan only — never loads a global payload "
            "into one process; aggregation is capped."
        ),
    }
