"""Road classification inventory for routing graphs (research).

Summarizes caller-supplied highway/class attributes without inventing
speeds or accessibility.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


KNOWN_CLASSES = (
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "unclassified", "residential", "service", "track", "path",
    "footway", "cycleway", "unknown",
)


def inventory_road_classes(
        *,
        graph_id: str,
        edges: Sequence[Mapping],
) -> dict:
    """Count edges by road class from caller-supplied attributes."""
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    counts: dict[str, int] = {c: 0 for c in KNOWN_CLASSES}
    other = 0
    missing = 0
    for raw in edges:
        if not isinstance(raw, Mapping):
            missing += 1
            continue
        cls = str(
            raw.get("road_class")
            or raw.get("highway")
            or raw.get("class")
            or ""
        ).strip().lower()
        if not cls:
            missing += 1
            counts["unknown"] += 1
            continue
        if cls in counts:
            counts[cls] += 1
        else:
            other += 1
    total = sum(counts.values()) + other
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "edge_count": total,
        "by_class": counts,
        "other_count": other,
        "missing_or_invalid": missing,
        "speeds_invented": False,
        "access_invented": False,
        "production_wired": False,
        "note": (
            "Road class inventory only — does not invent default speeds "
            "or accessibility; OSM evaluation_only stays non-publishable."
        ),
    }
