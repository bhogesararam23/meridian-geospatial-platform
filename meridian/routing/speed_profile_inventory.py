"""Inventory speed / classification attributes without inventing values.

Reports coverage of ``maxspeed`` / ``road_class`` / profile-related fields.
Does not invent km/h defaults for missing speeds.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


SPEED_FIELDS = ("maxspeed", "maxspeed_kmh", "speed_kmh", "road_class", "highway")


def _classify(value: object) -> str:
    if value is None:
        return "missing"
    if isinstance(value, str) and value.strip().casefold() in (
            "", "unknown", "unk", "?"):
        return "unknown"
    if isinstance(value, (int, float)) and not (
            value == value and abs(float(value)) != float("inf")):  # NaN/inf
        return "unknown"
    return "present"


def inventory_speed_profiles(edges: Sequence[Mapping]) -> dict:
    """Count presence of speed/class fields across edges."""
    per_field = {
        f: {"present": 0, "missing": 0, "unknown": 0} for f in SPEED_FIELDS
    }
    numeric_speeds = 0
    total = 0
    for e in edges:
        if not isinstance(e, Mapping):
            continue
        total += 1
        for f in SPEED_FIELDS:
            state = _classify(e.get(f))
            per_field[f][state] += 1
        for f in ("maxspeed", "maxspeed_kmh", "speed_kmh"):
            v = e.get(f)
            if isinstance(v, (int, float)) and v == v and float(v) > 0:
                numeric_speeds += 1
                break
    return {
        "ok": True,
        "edge_count": total,
        "fields": per_field,
        "numeric_speed_count": numeric_speeds,
        "numeric_speed_fraction": (numeric_speeds / total) if total else 0.0,
        "note": (
            "Inventory only — missing maxspeed stays missing; does not "
            "invent default speeds or road-class speed tables."
        ),
    }
