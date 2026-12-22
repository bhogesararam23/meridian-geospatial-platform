"""Incremental tile rebuild planning from dirty XYZ regions.

Combines regional encode shards with an incremental dirty set so a
global tileset need not be re-encoded in one process. Research-only —
production encode stays sequential unless owner-approved.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.geo_compute.incremental import plan_incremental
from .region_encode_plan import plan_regional_encode


def plan_incremental_rebuild(
        *,
        base_zoom: int,
        min_zoom: int,
        max_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        previous_region_ids: Sequence[str],
        dirty_region_ids: Sequence[str] | None = None,
        change_bbox: Sequence[float] | None = None,
        max_regions: int = 4096,
        matrix: str = "webmercator",
) -> dict:
    """Plan which encode shards to rerun after a change set."""
    encode = plan_regional_encode(
        base_zoom=base_zoom,
        min_zoom=min_zoom,
        max_zoom=max_zoom,
        west=west, south=south, east=east, north=north,
        max_regions=max_regions,
        matrix=matrix,
    )
    incr = plan_incremental(
        previous_region_ids=previous_region_ids,
        dirty_region_ids=dirty_region_ids,
        change_bbox=change_bbox,
        base_zoom=base_zoom if change_bbox is not None else None,
        max_regions=max_regions,
    )
    recompute = set(incr["recompute"]) | set(incr["growth"])
    shards_rerun = [
        s for s in encode["shards"] if s["region_id"] in recompute
    ]
    shards_skip = [
        s for s in encode["shards"] if s["region_id"] not in recompute
    ]
    return {
        "ok": True,
        "encode": {
            "region_count": encode["region_count"],
            "shard_count": encode["shard_count"],
            "shared_coarse_zooms": encode["shared_coarse_zooms"],
            "truncated": encode["truncated"],
        },
        "incremental": {
            "recompute_count": incr["recompute_count"],
            "growth_count": incr["growth_count"],
            "skip_count": incr["skip_count"],
            "change_bbox_truncated": incr["change_bbox_truncated"],
        },
        "shards_rerun": shards_rerun,
        "shards_rerun_count": len(shards_rerun),
        "shards_skip": [{"shard_id": s["shard_id"],
                         "region_id": s["region_id"]} for s in shards_skip],
        "shards_skip_count": len(shards_skip),
        "rerun_shared_coarse": bool(shards_rerun) and bool(
            encode["shared_coarse_zooms"]),
        "production_default": "sequential",
        "executed": False,
        "note": (
            "Incremental tile rebuild plan only — does not encode tiles or "
            "activate tilesets; production encode remains sequential."
        ),
    }


def summarize_rebuild_savings(plan: Mapping) -> dict:
    """Report shard skip ratio for a rebuild plan (no timing claims)."""
    rerun = int(plan.get("shards_rerun_count") or 0)
    skip = int(plan.get("shards_skip_count") or 0)
    total = rerun + skip
    return {
        "ok": True,
        "shards_total": total,
        "shards_rerun": rerun,
        "shards_skip": skip,
        "skip_ratio": (skip / total) if total else None,
        "note": (
            "Count-based savings only — not wall-clock speedup; encode not "
            "executed."
        ),
    }
