"""Offline maps packaging plan for Meridian clients (research).

Composes artifact cache residency with tile verify-chain samples for a
bounded offline pack. Does not download tiles or activate tilesets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .artifact_cache_plan import plan_cache_residency
from meridian.tile.verify_chain import plan_verify_chain


def plan_offline_maps_pack(
        *,
        release_id: str,
        tileset_id: str,
        artifacts: Sequence[Mapping],
        max_bytes: int,
        sample_digests: Sequence[str] | None = None,
        sample_xyz: Sequence[str] | None = None,
        include_multires: bool = True,
) -> dict:
    """Plan an offline pack under a byte budget with verify checklist."""
    residency = plan_cache_residency(artifacts, max_bytes=max_bytes)
    chain = plan_verify_chain(
        release_id=release_id,
        tileset_id=tileset_id,
        sample_digests=sample_digests or [
            a.get("digest") for a in residency.get("keep") or []
            if isinstance(a, Mapping) and a.get("digest")
        ],
        sample_xyz=sample_xyz,
        include_multires=include_multires,
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "residency": residency,
        "verify_chain": chain,
        "include_multires": bool(include_multires),
        "pack_bytes": residency.get("used_bytes"),
        "activatable": False,
        "executed": False,
        "note": (
            "Offline maps pack plan only — does not fetch artifacts or "
            "activate tilesets; pair with client.platform_strategy."
        ),
    }
