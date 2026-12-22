"""Contraction-hierarchies publish gate (research → production boundary).

Refuses CH router enablement without measured DE-scale evidence and an
owner ADR. Never marks production_wired or publishable.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .ch_readiness import plan_ch_readiness, score_ch_readiness


REQUIRED_EVIDENCE = (
    "de_scale_speedup_ref",
    "parity_vs_dijkstra_ref",
    "owner_adr_id",
)


def gate_ch_publish(
        *,
        graph_id: str,
        readiness_evidence: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
        measured_speedup: float | None = None,
        min_speedup: float = 2.0,
        owner_adr_id: str | None = None,
) -> dict:
    """Decide whether CH artifacts may be considered for production use."""
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    plan = plan_ch_readiness(graph_id=graph_id)
    scored = score_ch_readiness(
        plan,
        readiness_evidence or {},
        measured_speedup=measured_speedup,
        min_speedup=min_speedup,
    )
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    adr = str(owner_adr_id or "").strip() or None
    missing = []
    if not refs:
        missing.append("evidence_refs")
    if not scored.get("speedup_ok"):
        missing.append("measured_speedup")
    if not adr:
        missing.append("owner_adr_id")
    if not scored.get("research_complete"):
        missing.append("ch_readiness.research_complete")
    allowed = len(missing) == 0
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "allowed": allowed,
        "production_wired": False,
        "publishable": False,
        "missing": missing,
        "measured_speedup": measured_speedup,
        "min_speedup": float(min_speedup),
        "owner_adr_id": adr,
        "evidence_refs": refs,
        "readiness": scored,
        "required_evidence": list(REQUIRED_EVIDENCE),
        "note": (
            "CH publish gate never sets production_wired or publishable — "
            "toy CH stays research-only until owner ADR + DE-scale evidence."
        ),
    }
