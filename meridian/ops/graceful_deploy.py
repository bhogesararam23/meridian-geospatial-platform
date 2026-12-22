"""Compose deploy + rollback plans into one release rehearsal card.

Wraps ``deploy_plan.plan_graceful_deploy`` and
``rollback_plan.plan_graceful_rollback`` without inventing live drain
success or executing swaps.
"""
from __future__ import annotations

from collections.abc import Sequence

from .deploy_plan import plan_graceful_deploy
from .rollback_plan import plan_graceful_rollback


def compose_release_rehearsal(
        *,
        release_id: str,
        rollback_release_id: str,
        smoke_paths: Sequence[str] | None = None,
        drain_timeout_s: float = 60.0,
        reason: str | None = None,
) -> dict:
    """Compose forward deploy and rollback checklists for one release."""
    deploy = plan_graceful_deploy(
        release_id=release_id,
        rollback_release_id=rollback_release_id,
        smoke_paths=smoke_paths,
        drain_timeout_s=drain_timeout_s,
    )
    rollback = plan_graceful_rollback(
        failed_release_id=release_id,
        rollback_release_id=rollback_release_id,
        smoke_paths=smoke_paths,
        reason=reason or "rehearsal",
    )
    return {
        "ok": True,
        "release_id": str(release_id),
        "rollback_release_id": str(rollback_release_id),
        "deploy": deploy,
        "rollback": rollback,
        "deploy_complete": False,
        "rollback_complete": False,
        "executed": False,
        "note": (
            "Release rehearsal composition only — does not drain live "
            "traffic or execute swaps; pair with recovery_evidence for "
            "live proof."
        ),
    }
