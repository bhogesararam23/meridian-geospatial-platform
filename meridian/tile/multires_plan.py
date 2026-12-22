"""Multi-resolution tile pyramid planning (research / planning only).

Builds zoom ladders over an AOI without activating tilesets or replacing
XYZ with H3/S2.
"""
from __future__ import annotations

from collections.abc import Sequence

from meridian.geo_compute.region_plan import plan_xyz_regions


def plan_multires_pyramid(
        *,
        min_zoom: int,
        max_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        max_regions_per_zoom: int = 4_096,
) -> dict:
    """Enumerate capped XYZ coverage per zoom between min and max inclusive."""
    if min_zoom < 0 or max_zoom > 16 or min_zoom > max_zoom:
        raise ValueError("zooms must satisfy 0 <= min_zoom <= max_zoom <= 16")
    levels = []
    truncated_any = False
    for z in range(int(min_zoom), int(max_zoom) + 1):
        plan = plan_xyz_regions(
            base_zoom=z,
            west=west, south=south, east=east, north=north,
            max_regions=max_regions_per_zoom,
        )
        truncated_any = truncated_any or bool(plan.get("truncated"))
        levels.append({
            "zoom": z,
            "region_count": plan.get("region_count"),
            "truncated": bool(plan.get("truncated")),
            "region_ids_sample": [
                r["region_id"] for r in (plan.get("regions") or [])[:8]
            ],
        })
    return {
        "ok": True,
        "min_zoom": int(min_zoom),
        "max_zoom": int(max_zoom),
        "bbox": [west, south, east, north],
        "level_count": len(levels),
        "levels": levels,
        "truncated_any": truncated_any,
        "index_scheme": "xyz",
        "h3_s2_replaced": False,
        "activatable": False,
        "executed": False,
        "note": (
            "Multi-resolution pyramid plan only — does not encode or "
            "activate tilesets; production encode stays sequential."
        ),
    }


def plan_overzoom_links(
        region_ids: Sequence[str],
        *,
        parent_steps: int = 1,
) -> dict:
    """Link leaf region ids to coarser parents for overzoom serving plans."""
    if parent_steps < 1 or parent_steps > 8:
        raise ValueError("parent_steps must be in 1..8")
    from meridian.geo_compute.spatial_shard import parent_region_id
    links = []
    for rid in region_ids:
        cur = str(rid)
        chain = [cur]
        for _ in range(parent_steps):
            p = parent_region_id(cur)
            if not p:
                break
            chain.append(p)
            cur = p
        links.append({"leaf": str(rid), "chain": chain})
    return {
        "ok": True,
        "link_count": len(links),
        "links": links,
        "activatable": False,
        "note": (
            "Overzoom link plan only — does not serve or activate tiles."
        ),
    }
