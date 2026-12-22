"""Compose soft-mode publish with multimodal readiness gates.

Never sets production_ready or invents sidewalks/cycleways.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .multimodal_gate import evaluate_multimodal_gate
from .soft_mode_publish_gate import gate_soft_mode_publish


def compose_soft_mode_multimodal(
        *,
        edges: Sequence[Mapping],
        profile_ids: Sequence[str] | None = None,
        evidence_refs: Sequence[str] | None = None,
        rights_review_complete: bool = False,
        min_present_fraction: float = 0.5,
) -> dict:
    """Fold soft-mode publish gate with multimodal coverage evaluation."""
    soft = gate_soft_mode_publish(
        edges=edges,
        profile_ids=profile_ids,
        evidence_refs=evidence_refs,
        rights_review_complete=rights_review_complete,
        min_present_fraction=min_present_fraction,
    )
    multi = evaluate_multimodal_gate(edges)
    return {
        "ok": True,
        "soft_mode": soft,
        "multimodal": multi,
        "production_ready": False,
        "any_production_ready": False,
        "sidewalks_invented": False,
        "cycleways_invented": False,
        "note": (
            "Soft-mode + multimodal compose only — never sets "
            "production_ready; does not invent sidewalks/cycleways; "
            "OSM evaluation_only stays non-publishable."
        ),
    }
