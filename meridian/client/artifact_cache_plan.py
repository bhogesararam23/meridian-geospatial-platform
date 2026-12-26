"""Local client artifact cache eviction / residency plan (research).

Plans which content-addressed tile/graph digests to retain offline under
a byte budget. Does not download artifacts and does not activate tilesets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def plan_cache_residency(
        artifacts: Sequence[Mapping],
        *,
        max_bytes: int,
) -> dict:
    """Select artifacts to keep under ``max_bytes`` by descending priority.

    Each artifact: ``{digest, bytes, priority?}`` (higher priority kept first).
    Unknown/invalid rows are skipped.
    """
    if max_bytes < 0:
        raise ValueError("max_bytes must be >= 0")
    rows: list[dict[str, Any]] = []
    skipped = 0
    for a in artifacts:
        if not isinstance(a, Mapping):
            skipped += 1
            continue
        dig = str(a.get("digest") or a.get("sha256") or "")
        if dig.startswith("sha256:"):
            dig = dig[7:]
        try:
            size = int(a.get("bytes") or a.get("size") or -1)
            pri = float(a.get("priority") or 0)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if size < 0 or not dig:
            skipped += 1
            continue
        rows.append({"digest": dig, "bytes": size, "priority": pri,
                     "kind": a.get("kind")})
    rows.sort(key=lambda r: (-r["priority"], r["digest"]))
    keep, evict = [], []
    used = 0
    for r in rows:
        if used + r["bytes"] <= max_bytes:
            keep.append(r)
            used += r["bytes"]
        else:
            evict.append(r)
    return {
        "ok": True,
        "max_bytes": max_bytes,
        "used_bytes": used,
        "keep_count": len(keep),
        "evict_count": len(evict),
        "skipped": skipped,
        "keep": keep,
        "evict": evict,
        "note": (
            "Client cache residency plan only — does not fetch or delete "
            "artifacts; does not activate tilesets."
        ),
    }
