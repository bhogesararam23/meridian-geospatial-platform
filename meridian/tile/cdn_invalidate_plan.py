"""CDN / edge cache invalidation planning for tile publications.

Plans purge keys for content-addressed tile blobs and XYZ paths without
calling a CDN API or activating tilesets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_cdn_invalidation(
        *,
        tileset_id: str,
        digests: Sequence[str] | None = None,
        xyz_paths: Sequence[str] | None = None,
        release_id: str | None = None,
        max_keys: int = 10_000,
) -> dict:
    """Emit invalidation key lists for a tileset publication event."""
    if not str(tileset_id).strip():
        raise ValueError("tileset_id required")
    if max_keys < 1:
        raise ValueError("max_keys must be >= 1")

    keys: list[str] = []
    for d in digests or []:
        dig = str(d).strip()
        if dig.startswith("sha256:"):
            dig = dig[7:]
        if not dig:
            continue
        keys.append(f"/cas/sha256/{dig}")
        keys.append(f"/v1/tiles/{tileset_id}/by-digest/{dig}")
    for path in xyz_paths or []:
        p = str(path).strip().lstrip("/")
        if not p:
            continue
        keys.append(f"/v1/tiles/{tileset_id}/{p}")

    truncated = len(keys) > max_keys
    keys = keys[:max_keys]
    return {
        "ok": True,
        "tileset_id": str(tileset_id),
        "release_id": release_id,
        "key_count": len(keys),
        "keys": keys,
        "truncated": truncated,
        "max_keys": int(max_keys),
        "executed": False,
        "activatable": False,
        "note": (
            "CDN invalidation plan only — does not call a CDN, purge caches, "
            "or activate tilesets."
        ),
    }


def summarize_invalidation(plan: Mapping) -> dict:
    return {
        "ok": bool(plan.get("ok")),
        "tileset_id": plan.get("tileset_id"),
        "key_count": int(plan.get("key_count") or 0),
        "truncated": bool(plan.get("truncated")),
        "executed": bool(plan.get("executed")),
        "activatable": False,
        "note": plan.get("note"),
    }
