"""Landmark / ALT table inventory for hierarchical routing (research).

Records caller-supplied landmark sidecars without inventing distances
or enabling ALT in production routers.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def inventory_landmarks(
        *,
        graph_id: str,
        landmarks: Sequence[Mapping],
) -> dict:
    """Summarize landmark sidecar rows: id + optional degree/seed."""
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    rows = []
    missing = 0
    for raw in landmarks:
        if not isinstance(raw, Mapping):
            missing += 1
            continue
        lid = str(raw.get("landmark_id") or raw.get("id") or "").strip()
        if not lid:
            missing += 1
            continue
        rows.append({
            "landmark_id": lid,
            "node_id": raw.get("node_id"),
            "seed": raw.get("seed"),
            "has_distances": bool(raw.get("distances") or raw.get("digest")),
        })
    with_dist = sum(1 for r in rows if r["has_distances"])
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "landmark_count": len(rows),
        "with_distances_count": with_dist,
        "missing_or_invalid": missing,
        "landmarks": rows,
        "production_wired": False,
        "note": (
            "Landmark inventory only — does not invent distances or enable "
            "ALT in HTTP routers; MRALT01 digests must be caller-supplied."
        ),
    }


def gate_alt_enablement(
        inventory: Mapping,
        *,
        measured_speedup: float | None = None,
        min_speedup: float = 1.2,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Refuse ALT enablement without distances + measured speedup + refs."""
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    count = int(inventory.get("landmark_count") or 0)
    with_d = int(inventory.get("with_distances_count") or 0)
    speedup_ok = (
        measured_speedup is not None
        and float(measured_speedup) >= float(min_speedup)
    )
    allowed = (
        count > 0
        and with_d == count
        and speedup_ok
        and bool(refs)
    )
    return {
        "ok": True,
        "allowed": allowed,
        "production_wired": False,
        "landmark_count": count,
        "with_distances_count": with_d,
        "measured_speedup": measured_speedup,
        "evidence_refs": refs,
        "reason": (
            None if allowed else
            "need complete distances, measured_speedup>=min, evidence_refs"
        ),
        "note": (
            "Even when allowed, production_wired stays false — router wire "
            "requires separate owner ADR."
        ),
    }
