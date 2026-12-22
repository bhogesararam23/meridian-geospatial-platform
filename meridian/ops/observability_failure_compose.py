"""Compose distributed observability with failure-injection drills.

Never invents drill passes or enables live failure modes.
"""
from __future__ import annotations

from collections.abc import Sequence

from .distributed_observability import plan_distributed_observability
from .failure_injection_drill import plan_failure_injection_drill


def compose_observability_failure(
        *,
        drill_id: str,
        services: Sequence[str] | None = None,
        modes: Sequence[str] | None = None,
        target_services: Sequence[str] | None = None,
        inject_job_ids: Sequence[str] | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Fold observability signal plans with a failure-injection drill card."""
    obs = plan_distributed_observability(
        services=services,
        evidence_refs=evidence_refs,
    )
    drill = plan_failure_injection_drill(
        drill_id=drill_id,
        modes=modes or ("worker_crash_mid_lease",),
        target_services=target_services or services,
        inject_job_ids=inject_job_ids,
        evidence_refs=evidence_refs,
    )
    return {
        "ok": True,
        "observability": obs,
        "failure_drill": drill,
        "drill_complete": bool(drill.get("drill_complete")),
        "executed": False,
        "passes_invented": False,
        "note": (
            "Observability + failure compose only — drill_complete stays "
            "false without live evidence; does not enable production injectors."
        ),
    }
