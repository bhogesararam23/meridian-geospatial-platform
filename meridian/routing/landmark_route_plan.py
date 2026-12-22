"""Landmark / ALT query planning without inventing distances.

Plans ALT-assisted queries against caller-supplied landmark inventories.
Does not enable production routers or invent MRALT01 digests.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .landmark_inventory import inventory_landmarks, gate_alt_enablement


def plan_landmark_route(
        *,
        graph_id: str,
        source_node: str,
        target_node: str,
        landmarks: Sequence[Mapping],
        measured_speedup: float | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Plan a single landmark-assisted route query.

    Requires source/target node ids. Distances must already exist on
    landmark rows — never invented here.
    """
    src = str(source_node or "").strip()
    tgt = str(target_node or "").strip()
    if not src or not tgt:
        raise ValueError("source_node and target_node required")
    inv = inventory_landmarks(graph_id=graph_id, landmarks=landmarks)
    gate = gate_alt_enablement(
        inv,
        measured_speedup=measured_speedup,
        evidence_refs=evidence_refs,
    )
    usable = [
        r for r in (inv.get("landmarks") or [])
        if r.get("has_distances")
    ]
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "source_node": src,
        "target_node": tgt,
        "inventory": inv,
        "alt_gate": gate,
        "usable_landmark_count": len(usable),
        "landmarks_selected": [r["landmark_id"] for r in usable[:32]],
        "executed": False,
        "distances_invented": False,
        "production_wired": False,
        "path": None,
        "cost": None,
        "note": (
            "Landmark route plan only — does not invent distances or "
            "enable ALT in HTTP routers; pair with MRALT01 digests."
        ),
    }
