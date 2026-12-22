"""Hierarchical XYZ index links for incremental recomputation.

Builds parent→child pyramids over caller-supplied region ids without
replacing XYZ with H3/S2 and without materializing a planet tile list.
"""
from __future__ import annotations

from collections.abc import Sequence

from .spatial_shard import parent_region_id


def parse_region_id(region_id: str) -> tuple[int, int, int] | None:
    parts = str(region_id).split("/")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None


def child_region_ids(region_id: str) -> list[str]:
    """Four child cells one zoom finer (or empty if invalid)."""
    parsed = parse_region_id(region_id)
    if parsed is None:
        return []
    z, x, y = parsed
    if z >= 22:
        return []
    z2 = z + 1
    x2, y2 = x * 2, y * 2
    return [
        f"{z2}/{x2}/{y2}",
        f"{z2}/{x2 + 1}/{y2}",
        f"{z2}/{x2}/{y2 + 1}",
        f"{z2}/{x2 + 1}/{y2 + 1}",
    ]


def plan_hierarchy(
        region_ids: Sequence[str],
        *,
        include_children: bool = False,
        max_nodes: int = 65_536,
) -> dict:
    """Emit parent (and optional child) links for a capped region set."""
    if max_nodes < 1:
        raise ValueError("max_nodes must be >= 1")
    nodes: list = []
    truncated = False
    seen: set[str] = set()
    for rid in region_ids:
        rid_s = str(rid).strip()
        if not rid_s or rid_s in seen:
            continue
        if len(nodes) >= max_nodes:
            truncated = True
            break
        seen.add(rid_s)
        row = {
            "region_id": rid_s,
            "parent_id": parent_region_id(rid_s),
            "children": child_region_ids(rid_s) if include_children else None,
        }
        nodes.append(row)
    return {
        "ok": True,
        "node_count": len(nodes),
        "nodes": nodes,
        "include_children": bool(include_children),
        "truncated": truncated,
        "index_scheme": "xyz",
        "h3_s2_replaced": False,
        "executed": False,
        "note": (
            "Hierarchical XYZ index plan only — does not replace coverage "
            "cells with H3/S2 or load a planet pyramid into memory."
        ),
    }


def dirty_ancestors(region_ids: Sequence[str]) -> dict:
    """Collect unique ancestor region ids for incremental invalidate."""
    ancestors: list[str] = []
    seen: set[str] = set()
    for rid in region_ids:
        cur = parent_region_id(str(rid))
        while cur and cur not in seen:
            seen.add(cur)
            ancestors.append(cur)
            cur = parent_region_id(cur)
    return {
        "ok": True,
        "input_count": len(list(region_ids)),
        "ancestor_count": len(ancestors),
        "ancestors": ancestors,
        "note": (
            "Ancestor expand only — does not invent dirty leaf regions "
            "beyond caller-supplied ids."
        ),
    }
