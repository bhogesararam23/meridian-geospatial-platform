"""Readiness gate for multimodal / soft-mode transfer claims.

Combines multimodal coverage with soft_mode_gate. Never marks profiles
production_ready and never invents sidewalks, bike lanes, or GTFS.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .mode_profile_inventory import inventory_mode_profiles
from .multimodal import profile_edge_coverage, soft_mode_gap
from .soft_mode_gate import evaluate_soft_mode_gate


def evaluate_multimodal_gate(
        edges: Sequence[Mapping],
        *,
        min_soft_fraction: float = 0.1,
        rights_review_complete: bool = False,
) -> dict:
    """Assess whether multimodal soft profiles may claim readiness."""
    if not (0.0 <= min_soft_fraction <= 1.0):
        raise ValueError("min_soft_fraction must be in [0, 1]")
    coverage = profile_edge_coverage(edges)
    gaps = soft_mode_gap(coverage)
    soft_gate = evaluate_soft_mode_gate(edges)
    modes = inventory_mode_profiles(include_soft=True)
    fractions = coverage.get("fractions") or {}
    bike_frac = float(fractions.get("bicycle") or 0.0)
    foot_frac = float(fractions.get("pedestrian") or 0.0)
    coverage_ok = bike_frac >= min_soft_fraction and foot_frac >= min_soft_fraction
    return {
        "ok": True,
        "min_soft_fraction": min_soft_fraction,
        "coverage": coverage,
        "gaps": gaps,
        "soft_mode_gate": soft_gate,
        "mode_profiles": modes,
        "coverage_threshold_met": coverage_ok,
        "rights_review_complete": bool(rights_review_complete),
        "transfers_invented": False,
        "schedules_invented": False,
        "any_production_ready": False,
        "production_ready": False,
        "note": (
            "Multimodal gate never sets production_ready — soft modes need "
            "soft_mode_gate + rights review; does not invent sidewalks, "
            "cycleways, or transit schedules."
        ),
    }
