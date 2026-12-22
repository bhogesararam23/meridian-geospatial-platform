"""Accessibility-aware costing helpers (research; no invented standards).

Applies caller-supplied per-edge multipliers to a base cost sequence.
Does not invent ADA grades, curb cuts, or sidewalk presence — those
must come from admitted sources with provenance.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def apply_edge_multipliers(
        base_costs: Sequence[float],
        edge_ids: Sequence[int | str],
        multipliers: Mapping[int | str, float] | None,
        *,
        default_multiplier: float = 1.0,
) -> list[float]:
    """Return ``base_costs[i] * multipliers.get(edge_ids[i], default)``.

    Rejects non-positive multipliers (would break Dijkstra assumptions).
    """
    if len(base_costs) != len(edge_ids):
        raise ValueError("base_costs and edge_ids length mismatch")
    mults = multipliers or {}
    out: list[float] = []
    for cost, eid in zip(base_costs, edge_ids, strict=False):
        m = float(mults.get(eid, default_multiplier))
        if not (m > 0.0) or m != m:  # noqa: PLR0124 — NaN check
            raise ValueError(f"invalid multiplier {m!r} for edge {eid!r}")
        out.append(float(cost) * m)
    return out


def summarize_accessibility_coverage(
        edge_ids: Sequence[int | str],
        multipliers: Mapping[int | str, float] | None,
) -> dict:
    """Report how many edges have an explicit accessibility multiplier."""
    mults = multipliers or {}
    covered = sum(1 for e in edge_ids if e in mults)
    return {
        "edge_count": len(edge_ids),
        "with_multiplier": covered,
        "without_multiplier": len(edge_ids) - covered,
        "coverage_fraction": (
            covered / len(edge_ids) if edge_ids else 0.0
        ),
        "note": (
            "Missing multipliers are not treated as accessible or "
            "inaccessible — callers must decide default_multiplier"
        ),
    }
