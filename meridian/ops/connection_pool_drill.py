"""Database connection pool drill planning (offline).

Composes connection_pool_plan without enabling MERIDIAN_PG_BUDGET or
claiming pool health from config alone.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .connection_pool_plan import plan_connection_pool


def plan_connection_pool_drill(
        *,
        max_server_conn: int,
        app_processes: int = 1,
        workers_per_process: int = 1,
        evidence: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Plan a connection-pool readiness drill."""
    plan = plan_connection_pool(
        max_server_conn=max_server_conn,
        app_processes=app_processes,
        workers_per_process=workers_per_process,
    )
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    ev = dict(evidence or {})
    has_live = bool(ev.get("pool_healthy") and ev.get("checkout_ok"))
    return {
        "ok": True,
        "plan": plan,
        "evidence_refs": refs,
        "evidence_keys_present": sorted(ev.keys()),
        "drill_complete": False,
        "pg_budget_enabled": False,
        "executed": False,
        "live_signals_present": has_live,
        "note": (
            "Connection pool drill plan only — never enables "
            "MERIDIAN_PG_BUDGET; drill_complete stays false without live "
            "evidence."
        ),
    }
