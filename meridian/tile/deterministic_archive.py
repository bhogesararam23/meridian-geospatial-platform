"""Deterministic tile archive manifests (research).

Builds sorted, content-addressed manifest rows for tile digests so
archives are reproducible. Does not write archives or activate tilesets.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence


def build_tile_manifest(
        *,
        tileset_id: str,
        release_id: str,
        entries: Sequence[Mapping],
) -> dict:
    """Build a deterministic manifest from caller-supplied tile rows.

    Each entry: ``{z, x, y, digest}`` or ``{path, digest}``.
    """
    if not str(tileset_id).strip() or not str(release_id).strip():
        raise ValueError("tileset_id and release_id required")
    rows = []
    for raw in entries:
        if not isinstance(raw, Mapping):
            continue
        dig = str(raw.get("digest") or raw.get("sha256") or "").removeprefix(
            "sha256:").strip().lower()
        if not dig:
            continue
        path = raw.get("path")
        if path:
            key = str(path).lstrip("/")
        else:
            try:
                z, x, y = int(raw["z"]), int(raw["x"]), int(raw["y"])
            except (KeyError, TypeError, ValueError):
                continue
            key = f"{z}/{x}/{y}"
        rows.append({"key": key, "digest": dig})
    rows.sort(key=lambda r: r["key"])
    blob = json.dumps(
        {"tileset_id": tileset_id, "release_id": release_id, "tiles": rows},
        sort_keys=True, separators=(",", ":"),
    )
    manifest_digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "tileset_id": str(tileset_id),
        "release_id": str(release_id),
        "tile_count": len(rows),
        "tiles": rows,
        "manifest_sha256": manifest_digest,
        "activatable": False,
        "written": False,
        "note": (
            "Deterministic manifest only — does not write archive bytes or "
            "activate tilesets."
        ),
    }
