"""Inventory soft-mode attributes available from admitted road sources.

Does not invent sidewalks, bike lanes, or curb ramps. Reports which
fields Meridian already carries on edges and which remain absent.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

# Fields the routing topology may already expose (TIGER-oriented).
KNOWN_EDGE_FIELDS = (
    "access_vehicle",
    "access_bicycle",
    "access_foot",
    "road_class",
    "road_kind",
    "oneway",
    "surface",
    "maxspeed_kmh",
    "name",
)

# Soft-mode attributes often desired but not asserted from TIGER alone.
ABSENT_UNLESS_SOURCED = (
    "sidewalk",
    "cycleway",
    "footway",
    "crossing",
    "kerb",
    "tactile_paving",
    "wheelchair",
    "incline",
    "width_m",
    "lit",
)


def inventory_edge_fields(edges: Sequence[Mapping]) -> dict:
    """Count presence of known vs absent soft-mode fields on edges."""
    known_present = {f: 0 for f in KNOWN_EDGE_FIELDS}
    absent_present = {f: 0 for f in ABSENT_UNLESS_SOURCED}
    n = 0
    for e in edges:
        if not isinstance(e, Mapping):
            continue
        n += 1
        for f in KNOWN_EDGE_FIELDS:
            if e.get(f) is not None and e.get(f) != "":
                known_present[f] += 1
        for f in ABSENT_UNLESS_SOURCED:
            if e.get(f) is not None and e.get(f) != "":
                absent_present[f] += 1
    return {
        "edge_count": n,
        "known_fields": known_present,
        "absent_unless_sourced": absent_present,
        "note": (
            "Absent fields are not false — TIGER does not provide them. "
            "Do not invent values; admit a lawful soft-mode source first. "
            "OSM remains evaluation_only."
        ),
    }
