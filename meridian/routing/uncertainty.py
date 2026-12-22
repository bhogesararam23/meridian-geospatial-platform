"""Geographic routing uncertainty states (directionality-focused v1).

Unknown, disputed, stale, and low-confidence are valid — never collapse
them into asserted facts. This module only classifies and reports.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .directionality import normalize_oneway


STATES = (
    "asserted",
    "unknown",
    "low_confidence",
    "stale",
    "disputed",
)


def edge_uncertainty(edge: Mapping, *,
                     stale: bool = False,
                     disputed: bool = False) -> dict:
    """Classify one edge's directional uncertainty."""
    ow = normalize_oneway(edge.get("oneway", "unknown"))
    if disputed:
        state = "disputed"
    elif stale:
        state = "stale"
    elif ow == "unknown":
        state = "unknown"
    else:
        conf = edge.get("direction_confidence") or edge.get("confidence")
        if conf in ("low", "partial", "exploratory"):
            state = "low_confidence"
        else:
            state = "asserted"
    return {
        "oneway": ow,
        "uncertainty": state,
        "exploratory_both_ways": ow == "unknown",
        "safe_for_verified_oneway_routing": state == "asserted" and ow in (
            "yes", "reverse", "no"),
    }


def summarize_uncertainty(edges: Sequence[Mapping], *,
                          stale_ids: set | None = None,
                          disputed_ids: set | None = None) -> dict:
    """Aggregate uncertainty across edges."""
    stale_ids = stale_ids or set()
    disputed_ids = disputed_ids or set()
    counts = {s: 0 for s in STATES}
    for i, e in enumerate(edges):
        if not isinstance(e, Mapping):
            counts["unknown"] += 1
            continue
        eid = e.get("edge_id", e.get("id", i))
        rec = edge_uncertainty(
            e,
            stale=eid in stale_ids,
            disputed=eid in disputed_ids,
        )
        counts[rec["uncertainty"]] += 1
    total = sum(counts.values())
    return {
        "ok": True,
        "edge_count": total,
        "counts": counts,
        "fraction_unknown": (
            counts["unknown"] / total if total else 0.0
        ),
        "fraction_asserted": (
            counts["asserted"] / total if total else 0.0
        ),
        "verified_oneway_ready": (
            total > 0 and counts["unknown"] == 0 and counts["disputed"] == 0
        ),
    }
