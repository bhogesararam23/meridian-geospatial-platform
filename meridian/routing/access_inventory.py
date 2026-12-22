"""Inventory access-restriction attributes on road edges (no invention).

Reports presence/absence/unknown of access-related fields without mapping
``unknown`` to asserted ``no``. Soft-mode profiles remain research-only.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


ACCESS_FIELDS = (
    "access",
    "motor_vehicle",
    "bicycle",
    "foot",
    "oneway",
    "maxspeed",
    "road_class",
)


def _classify(value: object) -> str:
    if value is None:
        return "missing"
    if isinstance(value, str) and value.strip().casefold() in (
            "", "unknown", "unk", "?"):
        return "unknown"
    return "present"


def inventory_edge_access(edges: Sequence[Mapping]) -> dict:
    """Count access-field states across edges."""
    per_field = {
        f: {"present": 0, "missing": 0, "unknown": 0} for f in ACCESS_FIELDS
    }
    total = 0
    for e in edges:
        if not isinstance(e, Mapping):
            continue
        total += 1
        for f in ACCESS_FIELDS:
            state = _classify(e.get(f))
            per_field[f][state] += 1
    return {
        "ok": True,
        "edge_count": total,
        "fields": per_field,
        "note": (
            "Inventory only — unknown/missing stay unknown; never maps "
            "unknown→no; does not invent sidewalks or access rights."
        ),
    }


def soft_mode_readiness(inventory: Mapping) -> dict:
    """Highlight soft-mode attribute coverage gaps from an inventory."""
    fields = inventory.get("fields") or {}
    bicycle = fields.get("bicycle") or {}
    foot = fields.get("foot") or {}
    n = int(inventory.get("edge_count") or 0)

    def _gap(stats: Mapping) -> dict:
        present = int(stats.get("present") or 0)
        return {
            "present": present,
            "present_fraction": (present / n) if n else 0.0,
            "unknown_or_missing": (
                int(stats.get("unknown") or 0) + int(stats.get("missing") or 0)
            ),
        }

    return {
        "ok": True,
        "edge_count": n,
        "bicycle": _gap(bicycle),
        "foot": _gap(foot),
        "production_ready": False,
        "note": (
            "Soft-mode readiness is informational — low present_fraction "
            "means soft profiles must not claim infrastructure certainty."
        ),
    }
