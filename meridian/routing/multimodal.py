"""Multimodal / soft-mode network helpers (research).

Profiles ``bicycle`` and ``pedestrian`` already exist in costing.
This module reports per-profile edge coverage and transfer feasibility
without inventing sidewalks, bike lanes, or transit schedules.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from . import costing


SOFT_PROFILES = ("bicycle", "pedestrian")
ALL_PROFILES = tuple(costing.PROFILES.keys())


def profile_edge_coverage(
        edges: Sequence[Mapping],
        profiles: Sequence[str] | None = None,
) -> dict:
    """Count traversable edges per profile from topology edge attrs."""
    profiles = tuple(profiles or ALL_PROFILES)
    for p in profiles:
        if p not in costing.PROFILES:
            raise ValueError(f"unknown profile {p!r}")
    counts = {p: 0 for p in profiles}
    total = 0
    for e in edges:
        if not isinstance(e, Mapping):
            continue
        total += 1
        for p in profiles:
            if costing.traversable(p, e):
                counts[p] += 1
    return {
        "edge_count": total,
        "traversable": counts,
        "fractions": {
            p: (counts[p] / total if total else 0.0) for p in profiles
        },
        "note": (
            "unknown access is treated as traversable per costing policy; "
            "does not prove sidewalks or bike infrastructure exist"
        ),
    }


def soft_mode_gap(coverage: Mapping) -> dict:
    """Highlight soft-mode gaps relative to car coverage."""
    trav = coverage.get("traversable") or {}
    car = int(trav.get("car") or 0)
    bike = int(trav.get("bicycle") or 0)
    foot = int(trav.get("pedestrian") or 0)
    return {
        "car_edges": car,
        "bicycle_edges": bike,
        "pedestrian_edges": foot,
        "bicycle_vs_car": (bike / car) if car else None,
        "pedestrian_vs_car": (foot / car) if car else None,
        "soft_modes_ready": bike > 0 and foot > 0,
        "note": (
            "Ratio gaps indicate missing access tags or explicit "
            "restrictions — not measured lane/sidewalk inventory"
        ),
    }


def transfer_penalty_s(
        from_profile: str,
        to_profile: str,
        *,
        same_mode_s: float = 0.0,
        soft_to_motor_s: float = 120.0,
        motor_to_soft_s: float = 90.0,
        soft_to_soft_s: float = 30.0,
) -> float:
    """Research transfer cost between profiles (no transit schedules).

    Positive seconds; callers may add these at mode-change nodes.
    """
    if from_profile not in costing.PROFILES or to_profile not in costing.PROFILES:
        raise ValueError("unknown profile")
    if from_profile == to_profile:
        return float(same_mode_s)
    from_soft = from_profile in SOFT_PROFILES
    to_soft = to_profile in SOFT_PROFILES
    if from_soft and to_soft:
        return float(soft_to_soft_s)
    if from_soft and not to_soft:
        return float(soft_to_motor_s)
    if not from_soft and to_soft:
        return float(motor_to_soft_s)
    return float(soft_to_soft_s)
