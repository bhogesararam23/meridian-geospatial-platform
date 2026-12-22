"""Directionality completeness scoring for routing graphs (research).

Scores caller-supplied oneway inventories without inventing direction
or mapping unknown → no.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def score_directionality_completeness(
        *,
        graph_id: str,
        edges: Sequence[Mapping],
) -> dict:
    """Summarize directionality attribute coverage.

    Recognized values: yes/no/unknown/disputed/stale/low. Never maps
    unknown → asserted no.
    """
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    counts = {
        "yes": 0,
        "no": 0,
        "unknown": 0,
        "disputed": 0,
        "stale": 0,
        "low": 0,
        "other": 0,
        "missing": 0,
    }
    for raw in edges:
        if not isinstance(raw, Mapping):
            counts["missing"] += 1
            continue
        val = str(
            raw.get("oneway")
            or raw.get("directionality")
            or raw.get("directed")
            or ""
        ).strip().lower()
        if not val:
            counts["missing"] += 1
            counts["unknown"] += 1
            continue
        if val in ("yes", "true", "1", "-1"):
            counts["yes"] += 1
        elif val in ("no", "false", "0"):
            counts["no"] += 1
        elif val in counts:
            counts[val] += 1
        else:
            counts["other"] += 1
    total = sum(counts.values()) - counts["missing"]  # missing also in unknown
    # recount properly
    total = len([e for e in edges if isinstance(e, Mapping)])
    asserted = counts["yes"] + counts["no"]
    unknownish = counts["unknown"] + counts["disputed"] + counts["stale"] + counts["low"]
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "edge_count": total,
        "counts": counts,
        "asserted_count": asserted,
        "unknownish_count": unknownish,
        "unknown_mapped_to_no": False,
        "production_wired": False,
        "note": (
            "Directionality completeness only — never maps unknown→no; "
            "does not invent oneway attributes; OSM evaluation_only."
        ),
    }
