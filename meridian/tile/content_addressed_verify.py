"""Content-addressed tile store verification planning (offline).

Composes CAS tile keys with verify_chain without activating tilesets or
inventing digests.
"""
from __future__ import annotations

from collections.abc import Sequence

from meridian.archive.content_addressed_tile_store import plan_tile_cas_puts
from .verify_chain import plan_verify_chain


def plan_content_addressed_verify(
        *,
        release_id: str,
        tileset_id: str,
        digests: Sequence[str],
        ext: str = "mvt",
) -> dict:
    """Plan CAS key layout + release verification for tile digests."""
    cas = plan_tile_cas_puts(digests, ext=ext)
    chain = plan_verify_chain(
        release_id=release_id,
        tileset_id=tileset_id,
        sample_digests=digests,
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "cas_puts": cas,
        "verify_chain": chain,
        "activated": False,
        "digests_invented": False,
        "executed": False,
        "note": (
            "Content-addressed tile verify plan only — does not activate "
            "tilesets or invent digests."
        ),
    }
