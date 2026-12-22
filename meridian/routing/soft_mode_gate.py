"""Readiness gate for soft-mode (pedestrian/cycling) routing claims.

Combines access + speed inventories. Refuses to mark profiles production
ready when attribute coverage is too thin — without inventing sidewalks
or bike lanes.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .access_inventory import inventory_edge_access, soft_mode_readiness
from .speed_profile_inventory import inventory_speed_profiles


def evaluate_soft_mode_gate(
        edges: Sequence[Mapping],
        *,
        min_present_fraction: float = 0.5,
) -> dict:
    """Return whether soft-mode profiles may claim operational readiness."""
    if not (0.0 <= min_present_fraction <= 1.0):
        raise ValueError("min_present_fraction must be in [0, 1]")
    access = inventory_edge_access(edges)
    readiness = soft_mode_readiness(access)
    speed = inventory_speed_profiles(edges)
    bicycle_ok = (
        float(readiness["bicycle"]["present_fraction"]) >= min_present_fraction
    )
    foot_ok = (
        float(readiness["foot"]["present_fraction"]) >= min_present_fraction
    )
    # Even high attribute presence is not enough without rights review.
    return {
        "ok": True,
        "min_present_fraction": min_present_fraction,
        "bicycle": {
            **readiness["bicycle"],
            "attribute_threshold_met": bicycle_ok,
            "production_ready": False,
        },
        "pedestrian": {
            **readiness["foot"],
            "attribute_threshold_met": foot_ok,
            "production_ready": False,
        },
        "speed_profiles": {
            "numeric_speed_fraction": speed.get("numeric_speed_fraction"),
            "edge_count": speed.get("edge_count"),
        },
        "edge_count": access.get("edge_count"),
        "any_production_ready": False,
        "note": (
            "Gate never sets production_ready=true — attribute coverage is "
            "necessary but not sufficient; rights review and admitted "
            "sources remain required. Does not invent sidewalks/bike lanes."
        ),
    }
