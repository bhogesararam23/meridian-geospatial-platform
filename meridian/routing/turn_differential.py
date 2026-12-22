"""Differential turn-restriction route checks (research).

Compares unrestricted vs restricted routing on the same OD without
inventing restriction geometry. Callers supply already-routed results
or costs from the offline/online engines.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def compare_route_costs(
        unrestricted: Mapping | None,
        restricted: Mapping | None,
        *,
        cost_key: str = "cost",
) -> dict:
    """Compare two route results with/without turn restrictions applied.

    Accepts gateway/offline-shaped dicts. Missing costs are reported —
    never fabricated. A higher restricted cost (or unreachability) is
    the expected signature of active restrictions.
    """
    def _cost(doc: Mapping | None) -> float | None:
        if not isinstance(doc, Mapping):
            return None
        if doc.get("error") or doc.get("ok") is False:
            return None
        for key in (cost_key, "best_cost", "duration_s", "distance_m"):
            if doc.get(key) is not None:
                try:
                    return float(doc[key])
                except (TypeError, ValueError):
                    return None
        return None

    u = _cost(unrestricted)
    r = _cost(restricted)
    delta = None if u is None or r is None else r - u
    return {
        "unrestricted_cost": u,
        "restricted_cost": r,
        "delta": delta,
        "restricted_unreachable": r is None and u is not None,
        "both_unreachable": u is None and r is None,
        "restriction_effect_detected": (
            (r is None and u is not None)
            or (delta is not None and delta > 1e-9)
        ),
        "note": (
            "Differential only — does not invent turn restrictions or "
            "claim production restriction coverage."
        ),
    }


def summarize_batch(rows: Sequence[Mapping]) -> dict:
    """Aggregate ``compare_route_costs`` rows for a sparse OD sample."""
    effects = 0
    unreachable = 0
    both_null = 0
    deltas = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if row.get("restriction_effect_detected"):
            effects += 1
        if row.get("restricted_unreachable"):
            unreachable += 1
        if row.get("both_unreachable"):
            both_null += 1
        if row.get("delta") is not None:
            try:
                deltas.append(float(row["delta"]))
            except (TypeError, ValueError):
                pass
    return {
        "pairs": len(rows),
        "restriction_effect_count": effects,
        "restricted_unreachable_count": unreachable,
        "both_unreachable_count": both_null,
        "delta_max": max(deltas) if deltas else None,
        "delta_mean": (
            round(sum(deltas) / len(deltas), 6) if deltas else None
        ),
        "note": "Sparse-network differential batch — not a full coverage claim",
    }
