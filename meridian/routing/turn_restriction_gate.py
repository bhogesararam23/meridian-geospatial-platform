"""Turn-restriction completeness gate for routing graphs (research).

Scores caller-supplied restriction inventories without inventing
restriction rows or enabling production routers.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def score_turn_restriction_completeness(
        *,
        graph_id: str,
        restriction_count: int,
        edges_with_turns: int | None = None,
        unknown_count: int = 0,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Score turn-restriction coverage for a graph generation.

    Completeness is ``unknown`` when edge turn denominators are absent.
    Never maps unknown → asserted complete.
    """
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    if restriction_count < 0 or unknown_count < 0:
        raise ValueError("counts must be >= 0")
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    ratio = None
    status = "unknown"
    if edges_with_turns is not None:
        if edges_with_turns < 0:
            raise ValueError("edges_with_turns must be >= 0")
        if edges_with_turns == 0:
            status = "empty_denominator"
            ratio = 0.0
        else:
            ratio = float(restriction_count) / float(edges_with_turns)
            if unknown_count > 0:
                status = "partial_unknown"
            elif ratio > 0:
                status = "present"
            else:
                status = "absent"
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "restriction_count": int(restriction_count),
        "edges_with_turns": edges_with_turns,
        "unknown_count": int(unknown_count),
        "ratio": ratio,
        "status": status,
        "evidence_refs": refs,
        "production_wired": False,
        "unknown_mapped_to_no": False,
        "note": (
            "Turn-restriction completeness score only — does not invent "
            "restriction rows or enable production routers; unknown stays "
            "unknown."
        ),
    }


def gate_turn_restriction_publish(
        score: Mapping,
        *,
        require_refs: bool = True,
        min_restriction_count: int = 1,
) -> dict:
    """Refuse production wiring without present status + refs."""
    status = str(score.get("status") or "")
    refs = list(score.get("evidence_refs") or [])
    count = int(score.get("restriction_count") or 0)
    reasons = []
    if status not in ("present",):
        reasons.append(f"status_{status or 'missing'}")
    if count < min_restriction_count:
        reasons.append("below_min_count")
    if require_refs and not refs:
        reasons.append("missing_evidence_refs")
    if score.get("unknown_mapped_to_no"):
        reasons.append("unknown_mapped_to_no")
    publishable = not reasons
    return {
        "ok": True,
        "publishable": publishable,
        "production_wired": False,
        "reasons": reasons,
        "graph_id": score.get("graph_id"),
        "note": (
            "Turn-restriction publish gate — never sets production_wired; "
            "OSM evaluation_only stays non-publishable."
        ),
    }
