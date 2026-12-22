"""Distributed road-graph processing plans over XYZ partitions.

Plans per-region graph jobs (QC, CH research, package stitch) without
loading a planet graph into one process. Does not invent edges.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .locality import plan_locality_assignments
from .region_plan import plan_xyz_regions
from .spatial_shard import plan_spatial_shards


KNOWN_JOBS = (
    "graph_qc",
    "connectivity",
    "package_structure",
    "ch_research",
    "alt_landmarks",
    "stitch_borders",
)


def plan_distributed_graph(
        *,
        base_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        job_kinds: Sequence[str] | None = None,
        workers: Sequence[Mapping] | None = None,
        max_regions: int = 4096,
        max_regions_per_shard: int | None = None,
) -> dict:
    """Emit per-region graph jobs with optional locality / shard packing."""
    kinds = []
    for k in (job_kinds or ("graph_qc", "connectivity")):
        name = str(k).strip()
        if name in KNOWN_JOBS and name not in kinds:
            kinds.append(name)
    if not kinds:
        raise ValueError(f"job_kinds must intersect {KNOWN_JOBS}")

    shard_plan = None
    if max_regions_per_shard is not None:
        shard_plan = plan_spatial_shards(
            base_zoom=base_zoom,
            west=west, south=south, east=east, north=north,
            max_regions_per_shard=int(max_regions_per_shard),
            max_regions=max_regions,
        )
        region_rows = []
        for sh in shard_plan.get("shards") or []:
            for rid in sh.get("region_ids") or []:
                region_rows.append({
                    "region_id": rid,
                    "shard_id": sh.get("shard_id"),
                    "bbox": None,
                })
        # Prefer bbox from underlying region enumeration when available.
        base_regions = plan_xyz_regions(
            base_zoom=base_zoom,
            west=west, south=south, east=east, north=north,
            max_regions=max_regions,
        )
        bbox_by = {
            r["region_id"]: r.get("bbox")
            for r in (base_regions.get("regions") or [])
        }
        for r in region_rows:
            r["bbox"] = bbox_by.get(r["region_id"])
        regions = {
            "region_count": len(region_rows),
            "truncated": bool(
                shard_plan.get("region_plan_truncated")
                or shard_plan.get("truncated_shards")
            ),
            "regions": region_rows,
        }
    else:
        regions = plan_xyz_regions(
            base_zoom=base_zoom,
            west=west, south=south, east=east, north=north,
            max_regions=max_regions,
        )

    jobs = []
    for r in regions.get("regions") or []:
        rid = r.get("region_id")
        for kind in kinds:
            row = {
                "job_id": f"{kind}-{rid}".replace("/", "-"),
                "region_id": rid,
                "kind": kind,
                "bbox": r.get("bbox"),
                "production_default": kind not in ("ch_research", "alt_landmarks"),
            }
            if r.get("shard_id"):
                row["shard_id"] = r.get("shard_id")
            jobs.append(row)

    assign = None
    if workers:
        assign = plan_locality_assignments(
            region_ids=[r.get("region_id") for r in regions.get("regions") or []],
            workers=workers,
        )
        by_region = {
            a["region_id"]: a["worker_id"]
            for a in assign.get("assignments") or []
        }
        for j in jobs:
            j["worker_id"] = by_region.get(j["region_id"])

    return {
        "ok": True,
        "base_zoom": int(base_zoom),
        "job_kinds": kinds,
        "region_count": regions.get("region_count"),
        "truncated": regions.get("truncated"),
        "job_count": len(jobs),
        "jobs": jobs,
        "locality": assign,
        "shards": shard_plan,
        "executed": False,
        "note": (
            "Distributed graph plan only — does not load planet graphs or "
            "enable toy CH/ALT in production routers."
        ),
    }
