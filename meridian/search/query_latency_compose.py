"""Compose search latency eval with federated cache metrics (offline).

Does not invent live A/B timings or change QueryCache TTL default 0.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .latency_eval import summarize_latencies
from .query_cache_federation import fold_federated_metrics


def compose_query_latency(
        *,
        latency_samples: Sequence[Mapping],
        cache_samples: Sequence[Mapping] | None = None,
) -> dict:
    """Fold caller-supplied latency and optional cache samples."""
    latency = summarize_latencies(latency_samples)
    cache = None
    if cache_samples is not None:
        cache = fold_federated_metrics(cache_samples)
    return {
        "ok": True,
        "latency": latency,
        "cache": cache,
        "ttl_default": 0,
        "ttl_changed": False,
        "live_ab": False,
        "timings_invented": False,
        "note": (
            "Query latency compose only — samples must be caller-supplied; "
            "TTL default stays 0; not live A/B."
        ),
    }
