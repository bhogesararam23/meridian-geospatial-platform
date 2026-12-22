"""Deterministic tile archive publication planning (offline).

Composes deterministic_archive + regional_publication without activating
tilesets or inventing digests.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .deterministic_archive import build_tile_manifest
from .regional_publication import plan_regional_publication


def plan_deterministic_publish(
        *,
        release_id: str,
        tileset_id: str,
        region_id: str,
        tile_entries: Sequence[Mapping],
        immutable: bool = True,
) -> dict:
    """Plan a deterministic, region-scoped tile archive publication."""
    manifest = build_tile_manifest(
        tileset_id=tileset_id,
        release_id=release_id,
        entries=tile_entries,
    )
    digests = []
    for e in tile_entries:
        if isinstance(e, Mapping) and e.get("digest"):
            digests.append(str(e["digest"]))
    pub = plan_regional_publication(
        release_id=release_id,
        region_id=region_id,
        digests=digests,
        immutable=immutable,
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "region_id": str(region_id),
        "manifest": manifest,
        "publication": pub,
        "activated": False,
        "digests_invented": False,
        "executed": False,
        "note": (
            "Deterministic publish plan only — does not activate tilesets "
            "or invent digests; production encode stays sequential."
        ),
    }
