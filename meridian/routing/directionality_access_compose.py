"""Compose directionality and access completeness inventories.

Never maps unknown → asserted no; does not invent attributes.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .access_completeness import score_access_completeness
from .directionality_completeness import score_directionality_completeness


def compose_directionality_access(
        *,
        graph_id: str,
        edges: Sequence[Mapping],
) -> dict:
    """Fold directionality and access completeness summaries for one edge set."""
    directionality = score_directionality_completeness(
        graph_id=graph_id,
        edges=edges,
    )
    access = score_access_completeness(
        graph_id=graph_id,
        edges=edges,
    )
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "directionality": directionality,
        "access": access,
        "unknown_mapped_to_no": False,
        "attributes_invented": False,
        "note": (
            "Directionality + access compose only — unknown stays unknown; "
            "never maps unknown→no; does not invent attributes."
        ),
    }