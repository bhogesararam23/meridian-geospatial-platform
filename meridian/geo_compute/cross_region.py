"""Cross-region query planning over XYZ partitions.

Given a query bbox (or point), return the set of region_ids that must be
consulted — without loading global feature data into memory. Callers fan
out to per-region stores and merge results.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .region_plan import lonlat_to_tile, plan_xyz_regions, tile_bounds_deg


def regions_for_bbox(
        *,
        base_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        max_regions: int = 4096,
) -> dict:
    """Regions intersecting a lon/lat query bbox."""
    plan = plan_xyz_regions(
        base_zoom=base_zoom,
        west=west, south=south, east=east, north=north,
        max_regions=max_regions,
    )
    return {
        "ok": plan["ok"],
        "base_zoom": base_zoom,
        "query_bbox": [west, south, east, north],
        "region_count": plan["region_count"],
        "truncated": plan["truncated"],
        "enumerated_capacity": plan["enumerated_capacity"],
        "region_ids": [r["region_id"] for r in plan["regions"]],
        "regions": plan["regions"],
        "note": (
            "Cross-region fan-out plan only — execute per-region queries "
            "independently; do not assemble a global in-RAM index."
        ),
    }


def regions_for_point(
        *,
        base_zoom: int,
        lon: float,
        lat: float,
) -> dict:
    """Single region containing a lon/lat point."""
    z, x, y = lonlat_to_tile(lon, lat, base_zoom)
    rid = f"{z}/{x}/{y}"
    bbox = list(tile_bounds_deg(z, x, y))
    return {
        "ok": True,
        "base_zoom": base_zoom,
        "query_point": [lon, lat],
        "region_count": 1,
        "truncated": False,
        "region_ids": [rid],
        "regions": [{
            "region_id": rid, "z": z, "x": x, "y": y, "bbox": bbox,
        }],
        "note": "Point→single region; no global scan",
    }


def merge_region_hits(
        region_results: Sequence[Mapping],
        *,
        id_field: str = "id",
        limit: int | None = None,
) -> dict:
    """Merge per-region hit lists with stable de-duplication by id.

    Does not invent ranking — preserves first-seen order across regions
    in the order ``region_results`` is provided.
    """
    seen: set[str] = set()
    merged: list[dict] = []
    skipped_dup = 0
    for block in region_results:
        if not isinstance(block, Mapping):
            continue
        hits = block.get("hits") or block.get("results") or block.get("rows")
        if not isinstance(hits, list):
            continue
        for h in hits:
            if not isinstance(h, Mapping):
                continue
            eid = h.get(id_field, h.get("entity_id", h.get("document_id")))
            if eid is None:
                merged.append(dict(h))
            else:
                key = str(eid)
                if key in seen:
                    skipped_dup += 1
                    continue
                seen.add(key)
                merged.append(dict(h))
            if limit is not None and len(merged) >= int(limit):
                return {
                    "ok": True,
                    "hit_count": len(merged),
                    "skipped_dup": skipped_dup,
                    "truncated_by_limit": True,
                    "hits": merged,
                    "note": "Merge only — ranking is caller-defined",
                }
    return {
        "ok": True,
        "hit_count": len(merged),
        "skipped_dup": skipped_dup,
        "truncated_by_limit": False,
        "hits": merged,
        "note": "Merge only — ranking is caller-defined",
    }
