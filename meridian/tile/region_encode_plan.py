"""Regional tile encode planning over XYZ partitions (research).

Plans independent encode shards so a global tileset need not fit in one
process. Production encode remains sequential unless an owner-approved
opt-in path is enabled — this module only emits plans.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from meridian.geo_compute.region_plan import plan_xyz_regions


def plan_regional_encode(
        *,
        base_zoom: int,
        min_zoom: int,
        max_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        max_regions: int = 4096,
        matrix: str = "webmercator",
) -> dict:
    """Emit per-region encode shards covering a bbox at ``base_zoom``.

    Each shard owns tiles whose parent cell is the region at ``base_zoom``.
    Zooms coarser than ``base_zoom`` are listed as ``shared_coarse`` work
    that must run once (not once per region) to avoid duplicate publishes.
    """
    if min_zoom < 0 or max_zoom < min_zoom or max_zoom > 22:
        raise ValueError("invalid min_zoom/max_zoom")
    if base_zoom < min_zoom or base_zoom > max_zoom:
        raise ValueError("base_zoom must lie within [min_zoom, max_zoom]")
    regions = plan_xyz_regions(
        base_zoom=base_zoom,
        west=west, south=south, east=east, north=north,
        max_regions=max_regions,
    )
    coarse = list(range(min_zoom, base_zoom))
    fine = list(range(base_zoom, max_zoom + 1))
    shards = []
    for r in regions["regions"]:
        shards.append({
            "shard_id": f"enc-{r['region_id'].replace('/', '-')}",
            "region_id": r["region_id"],
            "cell": [r["x"], r["y"]],
            "bbox": r["bbox"],
            "zooms": fine,
            "matrix": matrix,
            "mode": "regional_owned",
        })
    return {
        "ok": True,
        "base_zoom": base_zoom,
        "min_zoom": min_zoom,
        "max_zoom": max_zoom,
        "matrix": matrix,
        "bbox": [west, south, east, north],
        "region_count": regions["region_count"],
        "truncated": regions["truncated"],
        "enumerated_capacity": regions["enumerated_capacity"],
        "shared_coarse_zooms": coarse,
        "shared_coarse_note": (
            "Encode once for the bbox at these zooms — not per region — "
            "to avoid duplicate coarse tiles."
        ),
        "shard_count": len(shards),
        "shards": shards,
        "production_default": "sequential",
        "note": (
            "Research regional encode plan only — production tile encode "
            "stays sequential unless an owner-approved opt-in is enabled."
        ),
    }


def summarize_makespan(
        plan: Mapping,
        *,
        seconds_per_shard: float,
        coarse_seconds: float = 0.0,
        workers: int = 1,
) -> dict:
    """Analytical makespan estimate (not a measured bench)."""
    if seconds_per_shard < 0 or coarse_seconds < 0:
        raise ValueError("durations must be non-negative")
    if workers < 1:
        raise ValueError("workers must be >= 1")
    n = int(plan.get("shard_count") or 0)
    sequential = coarse_seconds + n * seconds_per_shard
    parallel = coarse_seconds + (
        ((n + workers - 1) // workers) * seconds_per_shard if n else 0.0
    )
    return {
        "ok": True,
        "workers": workers,
        "shard_count": n,
        "seconds_per_shard": seconds_per_shard,
        "coarse_seconds": coarse_seconds,
        "sequential_s": sequential,
        "parallel_s": parallel,
        "speedup_vs_sequential": (
            (sequential / parallel) if parallel > 0 else 0.0
        ),
        "note": (
            "Analytical estimate only — not a measured encode benchmark "
            "and not authorization to enable parallel production encode."
        ),
    }
