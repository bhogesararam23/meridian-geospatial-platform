"""Content-addressed tile blob addressing helpers (local CAS).

Plans store keys for tile digests without writing blobs or activating
tilesets.
"""
from __future__ import annotations

from collections.abc import Sequence


def tile_cas_key(digest: str, *, ext: str = "mvt") -> dict:
    """Build a content-addressed key for a tile digest."""
    dig = str(digest).removeprefix("sha256:").strip().lower()
    if len(dig) < 4 or any(c not in "0123456789abcdef" for c in dig):
        raise ValueError("digest must be hex sha256")
    ext_s = str(ext or "mvt").lstrip(".")
    key = f"tiles/sha256/{dig[:2]}/{dig}.{ext_s}"
    return {
        "ok": True,
        "digest": dig,
        "key": key,
        "ext": ext_s,
        "note": "Key plan only — does not write CAS objects",
    }


def plan_tile_cas_puts(
        digests: Sequence[str],
        *,
        ext: str = "mvt",
        max_keys: int = 10_000,
) -> dict:
    """Plan CAS put keys for a list of tile digests."""
    if max_keys < 1:
        raise ValueError("max_keys must be >= 1")
    keys: list = []
    errors: list = []
    total_in = 0
    for d in digests:
        total_in += 1
        if len(keys) >= max_keys:
            continue
        try:
            keys.append(tile_cas_key(d, ext=ext))
        except ValueError as e:
            errors.append({"digest": d, "error": str(e)})
    truncated = total_in > max_keys
    return {
        "ok": len(errors) == 0,
        "key_count": len(keys),
        "keys": keys,
        "errors": errors,
        "truncated": truncated,
        "executed": False,
        "activatable": False,
        "note": (
            "CAS put plan only — does not store bytes or activate tilesets."
        ),
    }
