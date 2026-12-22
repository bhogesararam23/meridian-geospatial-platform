"""Tile cache invalidation planning across CDN and client layers.

Composes CDN invalidate keys with client zoom-band hints without
activating tilesets or inventing purge traffic.
"""
from __future__ import annotations

from collections.abc import Sequence

from .cdn_invalidate_plan import plan_cdn_invalidation


def plan_layered_invalidation(
        *,
        tileset_id: str,
        release_id: str | None = None,
        digests: Sequence[str] | None = None,
        xyz_paths: Sequence[str] | None = None,
        zoom_min: int | None = None,
        zoom_max: int | None = None,
) -> dict:
    """Plan CDN + client cache invalidation for a tileset publication."""
    cdn = plan_cdn_invalidation(
        tileset_id=tileset_id,
        digests=digests,
        xyz_paths=xyz_paths,
        release_id=release_id,
    )
    client = {
        "ok": True,
        "zoom_min": zoom_min,
        "zoom_max": zoom_max,
        "invalidate_outside_zoom": (
            zoom_min is not None and zoom_max is not None
        ),
        "note": (
            "Client zoom-band hint only — renderer invalidateOutsideZoom "
            "is a CPU cache hint, not RSS/GPU proof."
        ),
    }
    return {
        "ok": bool(cdn.get("ok")),
        "tileset_id": str(tileset_id),
        "release_id": release_id,
        "cdn": cdn,
        "client": client,
        "activatable": False,
        "executed": False,
        "note": (
            "Layered invalidation plan only — does not purge CDN or "
            "activate tilesets."
        ),
    }
