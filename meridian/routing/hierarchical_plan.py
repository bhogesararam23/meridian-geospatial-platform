"""Hierarchical / partitioned routing query plan (research).

Given source/target region ids and a partition inventory, decide which
local graphs and border overlays must be loaded — without assembling a
planet-scale graph in RAM.

Does not invent road geometry or directionality. Toy CH / ALT remain
opt-in research paths and are not production-wired here.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_partitioned_route(
        *,
        source_region: str,
        target_region: str,
        partition_ids: Sequence[str],
        border_overlays: Sequence[Mapping] | None = None,
) -> dict:
    """Plan which partitions + overlays a query may need.

    Same-region queries load one partition. Cross-region queries load
    source, target, and any overlay whose endpoint regions intersect the
    path corridor set (source∪target for the two-hop case; callers may
    expand corridor for multi-hop).
    """
    parts = [str(p) for p in partition_ids]
    if source_region not in parts:
        raise ValueError(f"source_region {source_region!r} not in partition_ids")
    if target_region not in parts:
        raise ValueError(f"target_region {target_region!r} not in partition_ids")

    same = source_region == target_region
    load_partitions = (
        [source_region] if same
        else sorted({source_region, target_region})
    )
    corridor = set(load_partitions)
    overlays_needed = []
    for ov in border_overlays or []:
        if not isinstance(ov, Mapping):
            continue
        a = str(ov.get("region_a") or ov.get("left") or "")
        b = str(ov.get("region_b") or ov.get("right") or "")
        oid = ov.get("overlay_id") or ov.get("key") or f"{a}|{b}"
        if a in corridor and b in corridor:
            overlays_needed.append({
                "overlay_id": oid,
                "region_a": a,
                "region_b": b,
                "digest": ov.get("digest") or ov.get("sha256"),
            })
        elif not same and (
                (a == source_region and b == target_region)
                or (b == source_region and a == target_region)):
            overlays_needed.append({
                "overlay_id": oid,
                "region_a": a,
                "region_b": b,
                "digest": ov.get("digest") or ov.get("sha256"),
            })

    return {
        "ok": True,
        "same_region": same,
        "source_region": source_region,
        "target_region": target_region,
        "load_partitions": load_partitions,
        "load_partition_count": len(load_partitions),
        "overlays": overlays_needed,
        "overlay_count": len(overlays_needed),
        "algorithms": {
            "local_default": "dijkstra_or_bidirectional",
            "optional_research": ["alt_landmarks", "contraction_hierarchies"],
            "production_wired": False,
        },
        "note": (
            "Partitioned route plan only — does not load graphs, invent "
            "edges, or enable toy CH/ALT in production routers."
        ),
    }


def summarize_hierarchy_levels(
        partitions: Sequence[Mapping],
        *,
        level_field: str = "level",
) -> dict:
    """Roll up partition counts by hierarchy level (caller-supplied)."""
    counts: dict[str, int] = {}
    for p in partitions:
        if not isinstance(p, Mapping):
            continue
        lvl = str(p.get(level_field, "0"))
        counts[lvl] = counts.get(lvl, 0) + 1
    return {
        "ok": True,
        "partition_count": sum(counts.values()),
        "levels": {k: counts[k] for k in sorted(counts.keys())},
        "note": "Inventory rollup only — not a contraction hierarchy",
    }
