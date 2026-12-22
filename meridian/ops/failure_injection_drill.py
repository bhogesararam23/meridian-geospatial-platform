"""Compose ops failure drills with acquire inject framing (offline).

Plans deterministic failure scenarios without inventing live outages.
Acquire ``wrap_worker`` remains the execution harness when tests run.
"""
from __future__ import annotations

from collections.abc import Sequence

from .failure_drill import plan_failure_drill
from .recovery_evidence import ops_readiness


def plan_failure_injection_drill(
        *,
        drill_id: str,
        modes: Sequence[str] | None = None,
        target_services: Sequence[str] | None = None,
        inject_job_ids: Sequence[str] | None = None,
        inject_kinds: Sequence[str] | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Compose failure-drill checklist with acquire inject targeting."""
    drill = plan_failure_drill(
        drill_id=drill_id,
        modes=modes,
        target_services=target_services,
    )
    inject_plan = {
        "fail_job_ids": [str(x) for x in (inject_job_ids or []) if str(x).strip()],
        "fail_kinds": [str(x) for x in (inject_kinds or []) if str(x).strip()],
        "harness": "acquire.failure_inject.wrap_worker",
        "executed": False,
    }
    readiness = ops_readiness()
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    return {
        "ok": True,
        "drill": drill,
        "inject": inject_plan,
        "ops_readiness": readiness,
        "evidence_refs": refs,
        "drill_complete": False,
        "executed": False,
        "outages_invented": False,
        "note": (
            "Failure injection drill composition only — does not invent "
            "live outages; pair with failure_inject.wrap_worker in tests; "
            "drill_complete stays false without live evidence."
        ),
    }
