"""Spatial sharding plans over XYZ regions (memory-bounded).

Packs regional cells into worker shards so peak memory tracks shard size,
not the full AOI. Does not replace XYZ with H3/S2 and does not launch
workers or invent coverage.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .region_plan import plan_xyz_regions


def parent_region_id(region_id: str) -> str | None:
    """Return parent XYZ id one zoom coarser, or None at z=0 / invalid."""
    parts = str(region_id).split("/")
    if len(parts) != 3:
        return None
    try:
        z, x, y = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None
    if z <= 0:
        return None
    return f"{z - 1}/{x // 2}/{y // 2}"


def plan_spatial_shards(
        *,
        base_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        max_regions_per_shard: int = 64,
        max_regions: int = 4_096,
        max_shards: int = 1_024,
) -> dict:
    """Enumerate XYZ regions then pack into memory-bounded shards.

    Shards are contiguous in enumeration order (row-major over the AOI
    tile window). Hierarchy links point each region to its parent cell.
    """
    if max_regions_per_shard < 1:
        raise ValueError("max_regions_per_shard must be >= 1")
    if max_shards < 1:
        raise ValueError("max_shards must be >= 1")

    region_plan = plan_xyz_regions(
        base_zoom=base_zoom,
        west=west,
        south=south,
        east=east,
        north=north,
        max_regions=max_regions,
    )
    regions = list(region_plan.get("regions") or [])
    shards: list[dict] = []
    truncated_shards = False
    for i in range(0, len(regions), max_regions_per_shard):
        if len(shards) >= max_shards:
            truncated_shards = True
            break
        chunk = regions[i:i + max_regions_per_shard]
        shard_id = f"shard-{len(shards):04d}"
        hierarchy = []
        for r in chunk:
            rid = r["region_id"]
            hierarchy.append({
                "region_id": rid,
                "parent_id": parent_region_id(rid),
            })
        shards.append({
            "shard_id": shard_id,
            "region_count": len(chunk),
            "region_ids": [r["region_id"] for r in chunk],
            "hierarchy": hierarchy,
        })

    packed = sum(s["region_count"] for s in shards)
    return {
        "ok": True,
        "base_zoom": base_zoom,
        "bbox": [west, south, east, north],
        "region_count": len(regions),
        "region_plan_truncated": bool(region_plan.get("truncated")),
        "shard_count": len(shards),
        "max_regions_per_shard": max_regions_per_shard,
        "truncated_shards": truncated_shards,
        "regions_in_shards": packed,
        "shards": shards,
        "executed": False,
        "index_scheme": "xyz",
        "h3_s2_replaced": False,
        "note": (
            "Spatial shard plan only — peak RAM should track "
            "max_regions_per_shard, not the full AOI; does not replace "
            "XYZ with H3/S2 or launch workers."
        ),
    }


def summarize_shard_balance(plan: Mapping) -> dict:
    """Load stats across shards from a ``plan_spatial_shards`` result."""
    shards = plan.get("shards") or []
    counts = [int(s.get("region_count") or 0) for s in shards if isinstance(s, Mapping)]
    total = sum(counts)
    return {
        "shard_count": len(counts),
        "total_regions": total,
        "max": max(counts) if counts else 0,
        "min": min(counts) if counts else 0,
        "spread": (max(counts) - min(counts)) if counts else 0,
        "mean": (total / len(counts)) if counts else 0.0,
        "note": "Shard balance metric only — not a scheduler",
    }
