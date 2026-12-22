"""Road-graph partitioning for hierarchical routing (research).

Plans geographic / metis-style shard cuts from caller-supplied partition
hints without inventing edge cuts or enabling production CH/ALT.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def plan_graph_partitions(
        *,
        graph_id: str,
        partitions: Sequence[Mapping],
        max_nodes_per_partition: int | None = None,
) -> dict:
    """Summarize caller-supplied graph partitions for hierarchical routing.

    Each partition needs ``partition_id`` and optional ``node_count`` /
    ``bbox`` / ``boundary_node_ids``. Does not invent cuts.
    """
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    rows: list[dict[str, Any]] = []
    skipped = []
    oversized = 0
    for raw in partitions:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        pid = str(raw.get("partition_id") or raw.get("id") or "").strip()
        if not pid:
            skipped.append({"reason": "missing_partition_id"})
            continue
        n = raw.get("node_count")
        node_count = int(n) if n is not None else None
        over = False
        if (
            max_nodes_per_partition is not None
            and node_count is not None
            and node_count > int(max_nodes_per_partition)
        ):
            over = True
            oversized += 1
        boundary = raw.get("boundary_node_ids") or raw.get("boundary_nodes") or []
        if isinstance(boundary, (str, bytes)):
            boundary = [boundary]
        rows.append({
            "partition_id": pid,
            "node_count": node_count,
            "bbox": raw.get("bbox"),
            "boundary_node_count": len(list(boundary)),
            "oversized": over,
            "region_id": raw.get("region_id"),
        })
    total_nodes = sum(r["node_count"] or 0 for r in rows if r["node_count"] is not None)
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "partitions": rows,
        "partition_count": len(rows),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "total_nodes_reported": total_nodes,
        "oversized_count": oversized,
        "max_nodes_per_partition": max_nodes_per_partition,
        "cuts_invented": False,
        "production_wired": False,
        "ch_enabled": False,
        "alt_enabled": False,
        "note": (
            "Graph partition plan only — does not invent edge cuts or "
            "enable CH/ALT production routers; keep OSM evaluation_only."
        ),
    }
