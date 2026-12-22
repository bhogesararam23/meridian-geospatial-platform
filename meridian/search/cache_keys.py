"""Search QueryCache key planning for federated lookups.

Wraps ``query_cache.normalize_cache_key`` with a prefixed key form for
operators. TTL default remains 0 (off) — this module does not enable caching.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping

from .query_cache import normalize_cache_key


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
    norm_kind = "search" if kind_s == "forward" else kind_s
    query = str(params.get("q") or params.get("query") or "")
    lang = params.get("lang")
    country = params.get("country")
    # Remaining params (excluding q/query/lang/country) go to extra.
    extra = {
        str(k): v for k, v in dict(params or {}).items()
        if k not in ("q", "query", "lang", "country") and v is not None
    }
    digest = normalize_cache_key(
        kind=norm_kind,
        query=query,
        generation_ids=list(generation_ids or []),
        lang=None if lang is None else str(lang),
        country=None if country is None else str(country),
        extra=extra,
    )
    return {
        "ok": True,
        "key": f"search:{norm_kind}:{digest[:32]}",
        "digest": digest,
        "kind": norm_kind,
        "generation_ids": sorted(
            str(g) for g in (generation_ids or []) if str(g).strip()),
        "note": (
            "Cache key plan only — QueryCache TTL default remains 0 (off); "
            "not a distributed coherence protocol."
        ),
    }
