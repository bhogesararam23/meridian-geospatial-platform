"""Soft-mode (pedestrian / cycling) publish gate composition.

Folds mode_profile_inventory + soft_mode_gate without setting
production_ready or inventing sidewalks/cycleways.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .mode_profile_inventory import inventory_mode_profiles, gate_mode_enablement
from .soft_mode_gate import evaluate_soft_mode_gate


def gate_soft_mode_publish(
        *,
        edges: Sequence[Mapping],
        profile_ids: Sequence[str] | None = None,
        evidence_refs: Sequence[str] | None = None,
        rights_review_complete: bool = False,
        min_present_fraction: float = 0.5,
) -> dict:
    """Refuse soft-mode production publish without rights + attribute coverage.

    Never sets production_ready. OSM evaluation_only stays non-publishable.
    """
    inv = inventory_mode_profiles(include_soft=True)
    soft_eval = evaluate_soft_mode_gate(
        edges,
        min_present_fraction=min_present_fraction,
    )
    wanted = [str(p) for p in (profile_ids or ("bicycle", "pedestrian"))]
    enablements = []
    for pid in wanted:
        enablements.append(gate_mode_enablement(
            pid,
            soft_mode_gate_complete=False,
            rights_review_complete=bool(rights_review_complete),
        ))
    return {
        "ok": True,
        "profile_ids": wanted,
        "inventory": inv,
        "soft_mode_eval": soft_eval,
        "enablements": enablements,
        "production_ready": False,
        "any_production_ready": False,
        "rights_review_complete": bool(rights_review_complete),
        "sidewalks_invented": False,
        "cycleways_invented": False,
        "evidence_refs": [str(r) for r in (evidence_refs or []) if str(r).strip()],
        "note": (
            "Soft-mode publish gate composition — never sets "
            "production_ready; does not invent sidewalks/cycleways; "
            "requires per-jurisdiction rights review."
        ),
    }
