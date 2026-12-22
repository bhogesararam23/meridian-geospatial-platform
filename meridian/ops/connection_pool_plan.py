"""Database connection pooling planning (evidence-oriented).

Plans pool sizing relative to ``MERIDIAN_PG_BUDGET`` / worker counts.
Does not open connections or enable the budget flag.
"""
from __future__ import annotations

from collections.abc import Mapping


def plan_connection_pool(
        *,
        max_server_conn: int,
        app_processes: int = 1,
        workers_per_process: int = 1,
        reserve_for_admin: int = 3,
        statement_timeout_ms: int | None = None,
) -> dict:
    """Recommend per-process pool size under a server connection ceiling."""
    if max_server_conn < 1:
        raise ValueError("max_server_conn must be >= 1")
    if app_processes < 1 or workers_per_process < 1:
        raise ValueError("app_processes and workers_per_process must be >= 1")
    if reserve_for_admin < 0:
        raise ValueError("reserve_for_admin must be >= 0")
    usable = max(0, int(max_server_conn) - int(reserve_for_admin))
    slots = int(app_processes) * int(workers_per_process)
    per_process = usable // int(app_processes) if app_processes else 0
    per_worker = usable // slots if slots else 0
    return {
        "ok": True,
        "max_server_conn": int(max_server_conn),
        "reserve_for_admin": int(reserve_for_admin),
        "usable_conn": usable,
        "app_processes": int(app_processes),
        "workers_per_process": int(workers_per_process),
        "recommended_pool_per_process": per_process,
        "recommended_pool_per_worker": per_worker,
        "statement_timeout_ms": statement_timeout_ms,
        "pg_budget_default_off": True,
        "enabled": False,
        "note": (
            "Pool plan only — MERIDIAN_PG_BUDGET stays default off; do not "
            "enable in production without review."
        ),
    }


def score_pool_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Score live pool evidence: ``{pool_configured, leak_check_passed, ...}``."""
    ev = dict(evidence or {})
    required = ("pool_configured", "health_check_passed")
    missing = [k for k in required if ev.get(k) is not True]
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "missing": missing,
        "enabled": False,
        "note": (
            "Evidence score only — does not enable PG budget or open "
            "connections."
        ),
    }
