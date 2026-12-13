"""Quality summary for penalty-method alternative routes (research).

Operates on the dict returned by ``alternatives.find_alternatives``.
Does not invent routes or claim traffic-aware optimality.
"""
from __future__ import annotations

from typing import Mapping, Sequence


def summarize_alternatives(result: Mapping | None) -> dict:
    """Aggregate stretch/share/diversity stats from an alternatives result."""
    if not isinstance(result, Mapping):
        return {
            "ok": False,
            "error": "result must be a mapping",
            "alternative_count": 0,
        }
    best = result.get("best")
    best_ok = isinstance(best, Mapping) and "error" not in best and best
    alts = list(result.get("alternatives") or [])
    stretches = []
    shares = []
    for a in alts:
        if not isinstance(a, Mapping):
            continue
        if a.get("stretch") is not None:
            try:
                stretches.append(float(a["stretch"]))
            except (TypeError, ValueError):
                pass
        if a.get("shared_fraction") is not None:
            try:
                shares.append(float(a["shared_fraction"]))
            except (TypeError, ValueError):
                pass
    # Pairwise diversity proxy: mean of (1 - shared_fraction) for alts.
    diversity = None
    if shares:
        diversity = round(sum(1.0 - s for s in shares) / len(shares), 6)
    return {
        "ok": bool(best_ok),
        "searches": int(result.get("searches") or 0),
        "best_cost": result.get("best_cost"),
        "alternative_count": len(alts),
        "stretch_min": min(stretches) if stretches else None,
        "stretch_max": max(stretches) if stretches else None,
        "stretch_mean": (
            round(sum(stretches) / len(stretches), 6) if stretches else None
        ),
        "shared_fraction_max": max(shares) if shares else None,
        "shared_fraction_mean": (
            round(sum(shares) / len(shares), 6) if shares else None
        ),
        "diversity_score": diversity,
        "note": (
            "Penalty-method QC only — not local optimality or traffic "
            "awareness; unknown directions still apply."
        ),
    }


def compare_alternative_sets(
        baseline: Mapping | None,
        candidate: Mapping | None,
) -> dict:
    """Compare two alternatives QC summaries (or raw find_alternatives dicts)."""
    b = summarize_alternatives(baseline)
    c = summarize_alternatives(candidate)
    return {
        "baseline": b,
        "candidate": c,
        "count_delta": c["alternative_count"] - b["alternative_count"],
        "diversity_delta": (
            None
            if b.get("diversity_score") is None
            or c.get("diversity_score") is None
            else round(
                float(c["diversity_score"]) - float(b["diversity_score"]), 6)
        ),
        "note": "Differential QC — does not prefer a method by itself.",
    }
