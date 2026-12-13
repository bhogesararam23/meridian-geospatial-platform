"""Distributed road-graph processing plans over XYZ partitions.

Plans per-region graph jobs (QC, CH research, package stitch) without
loading a planet graph into one process. Does not invent edges.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .locality import plan_locality_assignments
from .region_plan import plan_xyz_regions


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
) -> dict:
    """Emit per-region graph jobs with optional locality assignment."""
    kinds = []
    for k in (job_kinds or ("graph_qc", "connectivity")):
        name = str(k).strip()
        if name in KNOWN_JOBS and name not in kinds:
            kinds.append(name)
    if not kinds:
        raise ValueError(f"job_kinds must intersect {KNOWN_JOBS}")

    regions = plan_xyz_regions(
        base_zoom=base_zoom,
        west=west, south=south, east=east, north=north,
        max_regions=max_regions,
    )
    jobs = []
    for r in regions.get("regions") or []:
        rid = r.get("region_id")
        for kind in kinds:
            jobs.append({
                "job_id": f"{kind}-{rid}".replace("/", "-"),
                "region_id": rid,
                "kind": kind,
                "bbox": r.get("bbox"),
                "production_default": kind not in ("ch_research", "alt_landmarks"),
            })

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
        "executed": False,
        "note": (
            "Distributed graph plan only — does not load planet graphs or "
            "enable toy CH/ALT in production routers."
        ),
    }
