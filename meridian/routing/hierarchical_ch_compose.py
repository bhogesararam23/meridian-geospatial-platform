"""Compose hierarchical bakeoff scoring with CH publish gates.

Never wires CH into HTTP routers or invents DE-scale speedups.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .ch_publish_gate import gate_ch_publish
from .hierarchical_bakeoff import (
    inventory_bakeoff_candidates,
    score_hierarchical_bakeoff,
)


def compose_hierarchical_ch(
        *,
        graph_id: str,
        bakeoff_results: Sequence[Mapping],
        readiness_evidence: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
        measured_speedup: float | None = None,
        owner_adr_id: str | None = None,
        min_bakeoff_speedup: float = 1.2,
        min_ch_speedup: float = 2.0,
) -> dict:
    """Fold bakeoff inventory/score with CH publish gate for one graph."""
    inv = inventory_bakeoff_candidates()
    bakeoff = score_hierarchical_bakeoff(
        graph_id=graph_id,
        results=bakeoff_results,
        min_speedup=min_bakeoff_speedup,
        evidence_refs=evidence_refs,
    )
    ch = gate_ch_publish(
        graph_id=graph_id,
        readiness_evidence=readiness_evidence,
        evidence_refs=evidence_refs,
        measured_speedup=measured_speedup,
        min_speedup=min_ch_speedup,
        owner_adr_id=owner_adr_id,
    )
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "inventory": inv,
        "bakeoff": bakeoff,
        "ch_gate": ch,
        "production_wired": False,
        "publishable": False,
        "note": (
            "Hierarchical CH compose only — toy CH/ALT remain research; "
            "never wires HTTP routers or invents DE-scale speedups."
        ),
    }
