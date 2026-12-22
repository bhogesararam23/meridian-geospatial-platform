"""Compose content-addressed verify with multi-resolution pyramid plans.

Does not activate tilesets or invent digests.
"""
from __future__ import annotations

from collections.abc import Sequence

from .content_addressed_verify import plan_content_addressed_verify
from .multires_verify import plan_multires_verify


def compose_cas_multires(
        *,
        release_id: str,
        tileset_id: str,
        digests: Sequence[str],
        min_zoom: int,
        max_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        ext: str = "mvt",
) -> dict:
    """Fold CAS verify with multi-res pyramid verification for one tileset."""
    cas = plan_content_addressed_verify(
        release_id=release_id,
        tileset_id=tileset_id,
        digests=digests,
        ext=ext,
    )
    multires = plan_multires_verify(
        release_id=release_id,
        tileset_id=tileset_id,
        min_zoom=min_zoom,
        max_zoom=max_zoom,
        west=west,
        south=south,
        east=east,
        north=north,
        sample_digests=digests,
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "cas": cas,
        "multires": multires,
        "activated": False,
        "digests_invented": False,
        "executed": False,
        "note": (
            "CAS + multi-res compose only — does not activate tilesets or "
            "invent digests; production encode stays sequential."
        ),
    }
