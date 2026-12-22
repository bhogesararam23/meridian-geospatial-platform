"""Differential one-way / directionality route checks (research).

Compares routing under exploratory both-ways (unknown treated as
bidirectional) versus asserted one-way only. Never invents oneway
attributes — callers supply already-routed costs or edge sets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def compare_route_costs(
        exploratory: Mapping | None,
        asserted_only: Mapping | None,
        *,
        cost_key: str = "cost",
) -> dict:
    """Compare exploratory vs asserted-direction routing on the same OD.

    ``exploratory`` typically allows unknown edges both ways;
    ``asserted_only`` drops or blocks unknown edges. Higher asserted
    cost or unreachability is the expected signature of missing
    directionality — not proof of true one-way geometry.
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

    e = _cost(exploratory)
    a = _cost(asserted_only)
    delta = None if e is None or a is None else a - e
    return {
        "exploratory_cost": e,
        "asserted_only_cost": a,
        "delta": delta,
        "asserted_unreachable": a is None and e is not None,
        "both_unreachable": e is None and a is None,
        "directionality_effect_detected": (
            (a is None and e is not None)
            or (delta is not None and delta > 1e-9)
        ),
        "note": (
            "Differential only — does not invent oneway attributes; "
            "unknown remains exploratory both-ways until source-asserted."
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
        if row.get("directionality_effect_detected"):
            effects += 1
        if row.get("asserted_unreachable"):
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
        "directionality_effect_count": effects,
        "asserted_unreachable_count": unreachable,
        "both_unreachable_count": both_null,
        "delta_mean": (sum(deltas) / len(deltas)) if deltas else None,
        "delta_max": max(deltas) if deltas else None,
        "note": (
            "Sparse one-way differential summary — not a claim of "
            "verified bidirectional coverage."
        ),
    }
