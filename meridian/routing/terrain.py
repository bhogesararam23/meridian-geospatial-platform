"""Terrain-aware costing helpers (research; admitted DEM samples only).

Converts caller-supplied elevation samples or grades into positive cost
multipliers. Does not invent DEM coverage, vertical datums, or bridge/
tunnel grade-separation — those require admitted sources with provenance.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def grade_from_elevations(
        length_m: float,
        z0_m: float,
        z1_m: float,
) -> float:
    """Return rise/run grade (dimensionless). ``length_m`` must be > 0."""
    if not (length_m > 0.0) or length_m != length_m:
        raise ValueError(f"invalid length_m {length_m!r}")
    for z in (z0_m, z1_m):
        if z != z or not math.isfinite(z):
            raise ValueError(f"invalid elevation {z!r}")
    return (float(z1_m) - float(z0_m)) / float(length_m)


def slope_multiplier(
        grade: float,
        *,
        uphill_factor: float = 1.0,
        downhill_factor: float = 1.0,
        max_abs_grade: float = 0.35,
) -> float:
    """Map signed grade to a positive edge cost multiplier.

    ``uphill_factor`` / ``downhill_factor`` scale |grade| into additive
    penalties: ``1 + factor * |grade|`` for the matching direction.
    Grades beyond ``max_abs_grade`` are clamped (caller should filter
    impassable slopes separately if needed).
    """
    if grade != grade or not math.isfinite(grade):
        raise ValueError(f"invalid grade {grade!r}")
    if uphill_factor < 0.0 or downhill_factor < 0.0:
        raise ValueError("factors must be non-negative")
    if not (max_abs_grade > 0.0):
        raise ValueError("max_abs_grade must be positive")
    g = max(-max_abs_grade, min(max_abs_grade, float(grade)))
    if g >= 0.0:
        m = 1.0 + uphill_factor * g
    else:
        m = 1.0 + downhill_factor * (-g)
    if not (m > 0.0):
        raise ValueError(f"non-positive multiplier {m}")
    return m


def apply_terrain_multipliers(
        base_costs: Sequence[float],
        edge_ids: Sequence[int | str],
        multipliers: Mapping[int | str, float] | None,
        *,
        default_multiplier: float = 1.0,
) -> list[float]:
    """Return ``base_costs[i] * multipliers.get(edge_ids[i], default)``."""
    if len(base_costs) != len(edge_ids):
        raise ValueError("base_costs and edge_ids length mismatch")
    mults = multipliers or {}
    out: list[float] = []
    for cost, eid in zip(base_costs, edge_ids, strict=False):
        m = float(mults.get(eid, default_multiplier))
        if not (m > 0.0) or m != m:
            raise ValueError(f"invalid multiplier {m!r} for edge {eid!r}")
        out.append(float(cost) * m)
    return out


def multipliers_from_edge_grades(
        edge_ids: Sequence[int | str],
        grades: Mapping[int | str, float],
        *,
        uphill_factor: float = 3.0,
        downhill_factor: float = 0.5,
        max_abs_grade: float = 0.35,
) -> dict[int | str, float]:
    """Build per-edge multipliers from signed grades (caller-supplied)."""
    out: dict[int | str, float] = {}
    for eid in edge_ids:
        if eid not in grades:
            continue
        out[eid] = slope_multiplier(
            float(grades[eid]),
            uphill_factor=uphill_factor,
            downhill_factor=downhill_factor,
            max_abs_grade=max_abs_grade,
        )
    return out


def summarize_terrain_coverage(
        edge_ids: Sequence[int | str],
        grades_or_mults: Mapping[int | str, float] | None,
) -> dict:
    """Report how many edges carry explicit terrain attributes."""
    data = grades_or_mults or {}
    covered = sum(1 for e in edge_ids if e in data)
    return {
        "edge_count": len(edge_ids),
        "with_terrain": covered,
        "without_terrain": len(edge_ids) - covered,
        "coverage_fraction": (
            covered / len(edge_ids) if edge_ids else 0.0
        ),
        "note": (
            "Missing terrain is not flat or impassable — callers must "
            "decide default_multiplier and only use admitted DEM samples"
        ),
    }
