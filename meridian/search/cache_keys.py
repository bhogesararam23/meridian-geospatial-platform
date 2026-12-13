"""Search QueryCache key planning (in-process cache only).

Builds stable cache keys for autocomplete/search/reverse without
enabling the cache (TTL default remains 0 / off).
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


def build_cache_key(
        *,
        kind: str,
        params: Mapping[str, Any],
        generation_ids: list[str] | None = None,
) -> dict:
    """Deterministic key for an in-process QueryCache entry."""
    kind_s = str(kind or "").strip().lower()
    if kind_s not in ("autocomplete", "search", "forward", "reverse"):
        raise ValueError(
            "kind must be autocomplete|search|forward|reverse")
    # Normalize params: drop Nones, stringify, sort.
    clean = {}
    for k, v in dict(params or {}).items():
        if v is None:
            continue
        clean[str(k)] = v
    gids = sorted(str(g) for g in (generation_ids or []) if str(g).strip())
    payload = {
        "kind": kind_s if kind_s != "forward" else "search",
        "params": clean,
        "generation_ids": gids,
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      default=str)
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "key": f"search:{payload['kind']}:{digest[:32]}",
        "digest": digest,
        "payload": payload,
        "note": (
            "Cache key plan only — QueryCache TTL default remains 0 (off); "
            "not a distributed coherence protocol."
        ),
    }
