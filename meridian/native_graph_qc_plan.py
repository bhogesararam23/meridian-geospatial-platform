"""Native graph QC batch planning (offline).

Plans SCC / degrees / undirected_components jobs without inventing
connectivity or enabling production routers.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.native_surface import inventory_engine_surface


GRAPH_OPS = ("scc", "degrees", "undirected_components")


def plan_graph_qc_batch(
        *,
        jobs: Sequence[Mapping],
) -> dict:
    """Plan native graph QC ops for caller-supplied graph ids."""
    surface = inventory_engine_surface(include_research=False)
    available = set()
    for g in surface.get("groups") or []:
        if g.get("id") == "graph_qc":
            available = set(g.get("ops") or [])
            break
    planned = []
    skipped = []
    for raw in jobs:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        op = str(raw.get("op") or "").strip()
        gid = str(raw.get("graph_id") or raw.get("id") or "").strip()
        if not gid:
            skipped.append({"reason": "missing_graph_id", "op": op or None})
            continue
        if op not in GRAPH_OPS or op not in available:
            skipped.append({
                "graph_id": gid,
                "op": op or None,
                "reason": "unsupported_op",
            })
            continue
        planned.append({
            "graph_id": gid,
            "op": op,
            "executed": False,
            "result": None,
        })
    return {
        "ok": True,
        "jobs": planned,
        "job_count": len(planned),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "available_ops": sorted(available & set(GRAPH_OPS)),
        "executed": False,
        "results_invented": False,
        "production_wired": False,
        "note": (
            "Graph QC plan only — does not invent connectivity or wire "
            "production routers; pair with native_batch_plan."
        ),
    }
