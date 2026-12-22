"""Compose spatial ranking eval with entity-resolution eval suites.

Fixture MRR/hit@k only — not live A/B; does not invent place membership.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .entity_resolve_eval import evaluate_entity_resolution_suite
from .spatial_rank_eval import evaluate_spatial_rank_suite


def compose_spatial_entity_eval(
        *,
        spatial_cases: Sequence[Mapping],
        entity_cases: Sequence[Mapping],
) -> dict:
    """Fold spatial-rank and entity-resolution fixture suites."""
    spatial = evaluate_spatial_rank_suite(spatial_cases)
    entity = evaluate_entity_resolution_suite(entity_cases)
    return {
        "ok": True,
        "spatial_rank": spatial,
        "entity_resolution": entity,
        "live_ab": False,
        "membership_invented": False,
        "note": (
            "Spatial + entity eval compose only — fixture MRR/hit@k; "
            "not live A/B; does not invent place membership."
        ),
    }
