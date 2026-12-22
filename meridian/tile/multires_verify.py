"""Multi-resolution tile pyramid verification planning (offline).

Composes multires_plan with verify_chain without activating tilesets.
"""
from __future__ import annotations

from collections.abc import Sequence

from .multires_plan import plan_multires_pyramid
from .verify_chain import plan_verify_chain


def plan_multires_verify(
        *,
        release_id: str,
        tileset_id: str,
        min_zoom: int,
        max_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        sample_digests: Sequence[str] | None = None,
) -> dict:
    """Plan multi-res pyramid + verification for a tileset."""
    pyramid = plan_multires_pyramid(
        min_zoom=min_zoom,
        max_zoom=max_zoom,
        west=west,
        south=south,
        east=east,
        north=north,
    )
    chain = plan_verify_chain(
        release_id=release_id,
        tileset_id=tileset_id,
        sample_digests=sample_digests,
        include_multires=True,
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "pyramid": pyramid,
        "verify_chain": chain,
        "activated": False,
        "executed": False,
        "note": (
            "Multi-res verify plan only — does not activate tilesets; "
            "production encode stays sequential."
        ),
    }
