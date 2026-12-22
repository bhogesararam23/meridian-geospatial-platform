"""Access-restriction completeness scoring for routing graphs (research).

Scores caller-supplied access attributes without inventing sidewalks,
bike lanes, or mapping unknown → no.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


ACCESS_KEYS = ("access", "motor_vehicle", "bicycle", "foot", "hgv", "bus")


def score_access_completeness(
        *,
        graph_id: str,
        edges: Sequence[Mapping],
) -> dict:
    """Summarize access attribute coverage per key."""
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    by_key: dict[str, dict[str, int]] = {
        k: {"present": 0, "unknown": 0, "missing": 0} for k in ACCESS_KEYS
    }
    edge_count = 0
    for raw in edges:
        if not isinstance(raw, Mapping):
            continue
        edge_count += 1
        for key in ACCESS_KEYS:
            val = raw.get(key)
            if val is None or str(val).strip() == "":
                by_key[key]["missing"] += 1
                continue
            s = str(val).strip().lower()
            if s in ("unknown", "disputed", "stale", "low"):
                by_key[key]["unknown"] += 1
            else:
                by_key[key]["present"] += 1
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "edge_count": edge_count,
        "by_key": by_key,
        "unknown_mapped_to_no": False,
        "sidewalks_invented": False,
        "cycleways_invented": False,
        "production_wired": False,
        "note": (
            "Access completeness only — never maps unknown→no; does not "
            "invent sidewalks/cycleways; soft modes stay behind "
            "soft_mode_gate."
        ),
    }
