"""Offline navigation package publication planning.

Composes offline_package_gate with caller evidence. Never marks packages
production_ready or auto-publishes soft-mode bundles.
"""
from __future__ import annotations

from collections.abc import Mapping

from .offline_package_gate import (
    plan_offline_package_gate,
    score_offline_package_gate,
)


def plan_offline_package_publish(
        *,
        package_id: str,
        evidence: Mapping | None = None,
        soft_mode_production_ready: bool = False,
) -> dict:
    """Plan + score an offline package publication checklist."""
    plan = plan_offline_package_gate(package_id=package_id)
    scored = score_offline_package_gate(
        plan,
        evidence or {},
        soft_mode_production_ready=soft_mode_production_ready,
    )
    return {
        "ok": True,
        "package_id": str(package_id),
        "plan": plan,
        "score": scored,
        "publishable": False,
        "production_ready": False,
        "executed": False,
        "note": (
            "Offline package publish plan only — publishable stays false; "
            "owner activation and soft_mode rights review remain separate."
        ),
    }
