"""Compose offline maps + artifact cache plans (research).

Does not rewrite WebGL2 or invent residency measurements.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .offline_maps_plan import plan_offline_maps_pack
from .artifact_cache_plan import plan_cache_residency


def compose_offline_cache(
        *,
        release_id: str,
        tileset_id: str,
        artifacts: Sequence[Mapping],
        max_bytes: int,
        sample_digests: Sequence[str] | None = None,
) -> dict:
    """Compose offline pack selection with local artifact cache residency."""
    offline = plan_offline_maps_pack(
        release_id=release_id,
        tileset_id=tileset_id,
        artifacts=artifacts,
        max_bytes=max_bytes,
        sample_digests=sample_digests,
    )
    cache = plan_cache_residency(artifacts, max_bytes=max_bytes)
    return {
        "ok": True,
        "offline_maps": offline,
        "artifact_cache": cache,
        "rewrite_webgl2": False,
        "activated": False,
        "executed": False,
        "residency_invented": False,
        "note": (
            "Offline cache composition only — does not rewrite WebGL2, "
            "activate tilesets, or invent RSS/GPU residency; pair with "
            "measured decode_bench."
        ),
    }
