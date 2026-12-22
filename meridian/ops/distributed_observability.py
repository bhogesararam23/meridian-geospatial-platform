"""Distributed observability composition for workers + services (offline).

Composes worker_observability with observability_plan without inventing
scrape targets or message buses.
"""
from __future__ import annotations

from collections.abc import Sequence

from .worker_observability import plan_worker_observability
from .observability_plan import plan_observability


def plan_distributed_observability(
        *,
        services: Sequence[str] | None = None,
        include_traces: bool = False,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Plan metrics/logs/traces checklist for distributed Meridian services."""
    base = plan_observability(
        services=services,
        include_traces=include_traces,
        include_logs=True,
    )
    workers = plan_worker_observability(include_traces=include_traces)
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    return {
        "ok": True,
        "services": base,
        "workers": workers,
        "evidence_refs": refs,
        "scrape_targets_invented": False,
        "bus": None,
        "complete": False,
        "executed": False,
        "note": (
            "Distributed observability plan only — does not invent scrape "
            "targets or message buses; complete stays false without live "
            "evidence."
        ),
    }
