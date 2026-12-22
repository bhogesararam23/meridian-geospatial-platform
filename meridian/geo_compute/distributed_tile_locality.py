"""Compose distributed vector-tile jobs with artifact locality placement.

Does not invent digests, copy blobs, or activate tilesets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .artifact_locality import plan_artifact_placement
from .vector_tile_jobs import plan_distributed_vector_tiles


def plan_distributed_tile_locality(
        *,
        base_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        region_digests: Mapping[str, Sequence[str]],
        workers: Sequence[Mapping],
        max_regions_per_shard: int = 64,
        max_regions: int = 4_096,
        encode_kind: str = "mvt",
) -> dict:
    """Plan vector-tile shard jobs then place digests near worker homes."""
    tiles = plan_distributed_vector_tiles(
        base_zoom=base_zoom,
        west=west,
        south=south,
        east=east,
        north=north,
        max_regions_per_shard=max_regions_per_shard,
        max_regions=max_regions,
        encode_kind=encode_kind,
    )
    locality = plan_artifact_placement(
        region_digests=region_digests,
        workers=workers,
    )
    return {
        "ok": True,
        "vector_tiles": tiles,
        "locality": locality,
        "executed": False,
        "activated": False,
        "digests_invented": False,
        "blobs_copied": False,
        "note": (
            "Distributed tile locality plan only — production encode stays "
            "sequential; does not activate tilesets or copy remote blobs."
        ),
    }
