"""Federated QueryCache key planning across regional generations.

Plans cache keys for multi-region search without inventing hit rates or
changing the default TTL of 0.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .cache_keys import build_cache_key
from .query_cache_metrics import summarize_cache_samples


def plan_federated_cache_keys(
        *,
        query_text: str,
        generation_ids: Sequence[str],
        kind: str = "search",
        lang: str | None = None,
        country: str | None = None,
) -> dict:
    """Build per-generation and aggregate cache keys for a federated query."""
    gens = [str(g).strip() for g in generation_ids if str(g).strip()]
    params = {"q": query_text}
    if lang is not None:
        params["lang"] = lang
    if country is not None:
        params["country"] = country
    per = []
    for gid in gens:
        built = build_cache_key(
            kind=kind,
            params=params,
            generation_ids=[gid],
        )
        per.append({
            "generation_id": gid,
            "cache_key": built.get("key"),
            "digest": built.get("digest"),
        })
    aggregate = build_cache_key(
        kind=kind,
        params=params,
        generation_ids=gens,
    ) if gens else None
    return {
        "ok": True,
        "per_generation": per,
        "per_generation_count": len(per),
        "aggregate": aggregate,
        "ttl_default": 0,
        "ttl_changed": False,
        "hit_rates_invented": False,
        "note": (
            "Federated cache key plan only — QueryCache remains in-process; "
            "TTL default stays 0; does not invent hit rates."
        ),
    }


def fold_federated_metrics(
        samples: Sequence[Mapping],
) -> dict:
    """Summarize caller-supplied federated cache samples (no invention)."""
    summary = summarize_cache_samples(samples)
    return {
        "ok": True,
        "summary": summary,
        "ttl_default": 0,
        "ttl_changed": False,
        "hit_rates_invented": False,
        "note": (
            "Federated metrics fold only — samples must be caller-supplied; "
            "TTL default stays 0."
        ),
    }
