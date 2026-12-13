"""Distributed vector-tile generation job framing over XYZ shards.

Plans per-shard encode jobs without activating tilesets or loading a
planet feature set into one process. Production encode stays sequential.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .spatial_shard import plan_spatial_shards


def plan_distributed_vector_tiles(
        *,
        base_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        max_regions_per_shard: int = 64,
        max_regions: int = 4_096,
        encode_kind: str = "mvt",
) -> dict:
    """Emit shard-scoped vector tile encode jobs (research framing)."""
    kind = str(encode_kind).strip().lower() or "mvt"
    if kind not in ("mvt", "pbf", "research"):
        raise ValueError("encode_kind must be mvt|pbf|research")
    shards = plan_spatial_shards(
        base_zoom=base_zoom,
        west=west, south=south, east=east, north=north,
        max_regions_per_shard=max_regions_per_shard,
        max_regions=max_regions,
    )
    jobs = []
    for sh in shards.get("shards") or []:
        jobs.append({
            "job_id": f"vtile-{sh.get('shard_id')}",
            "shard_id": sh.get("shard_id"),
            "kind": "vector_tile_encode",
            "encode_kind": kind,
            "region_count": sh.get("region_count"),
            "region_ids": sh.get("region_ids"),
            "production_sequential": True,
        })
    return {
        "ok": True,
        "base_zoom": int(base_zoom),
        "encode_kind": kind,
        "shard_count": shards.get("shard_count"),
        "job_count": len(jobs),
        "jobs": jobs,
        "shards": shards,
        "activatable": False,
        "executed": False,
        "h3_s2_replaced": False,
        "note": (
            "Distributed vector-tile job framing only — production encode "
            "stays sequential; does not activate tilesets or load planet "
            "features into RAM."
        ),
    }
