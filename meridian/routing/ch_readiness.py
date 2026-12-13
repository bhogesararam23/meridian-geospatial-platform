"""Contraction-hierarchies readiness gate (research — never production).

Scores measured CH evidence without enabling toy CH in HTTP routers.
"""
from __future__ import annotations

from typing import Mapping, Sequence


REQUIRED_EVIDENCE = (
    "parity_with_dijkstra_on_fixture",
    "regional_graph_bench_recorded",
    "memory_footprint_recorded",
    "owner_review",
)


def plan_ch_readiness(*, graph_id: str) -> dict:
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "steps": [
            {"id": sid, "status": "pending", "required": True}
            for sid in REQUIRED_EVIDENCE
        ],
        "production_wired": False,
        "complete": False,
        "note": (
            "CH readiness plan only — toy CH stays research-only; never "
            "sets production_wired."
        ),
    }


def score_ch_readiness(
        plan: Mapping,
        evidence: Mapping,
        *,
        measured_speedup: float | None = None,
        min_speedup: float = 1.5,
) -> dict:
    """Score CH evidence; production_wired always false."""
    ev = dict(evidence or {})
    missing = [
        sid for sid in REQUIRED_EVIDENCE
        if ev.get(sid) is not True
    ]
    speedup_ok = (
        measured_speedup is not None
        and float(measured_speedup) >= float(min_speedup)
    )
    research_complete = len(missing) == 0 and speedup_ok
    return {
        "ok": research_complete,
        "research_complete": research_complete,
        "production_wired": False,
        "missing_evidence": missing,
        "measured_speedup": measured_speedup,
        "min_speedup": float(min_speedup),
        "speedup_ok": speedup_ok,
        "note": (
            "Even when research_complete, production_wired stays false — "
            "owner must approve a separate router wire ADR."
        ),
    }
