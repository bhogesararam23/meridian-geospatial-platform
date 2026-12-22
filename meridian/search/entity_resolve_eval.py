"""Entity resolution relevance evaluation (fixture-based).

Scores caller-supplied entity match cases without inventing merges or
membership.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .relevance_eval import evaluate_suite
from .entity_resolution import resolve_entities


def evaluate_entity_resolution_suite(
        cases: Sequence[Mapping],
        *,
        ks: Sequence[int] = (1, 5),
) -> dict:
    """Evaluate entity-resolution fixtures.

    Each case: ``query_id``, ``expected_ids``, and either pre-ranked
    ``results``/``ranked_ids`` or ``candidates`` scored via
    ``resolve_entities``.
    """
    prepared = []
    for raw in cases:
        if not isinstance(raw, Mapping):
            continue
        results = raw.get("results") or raw.get("hits")
        if results is None and raw.get("ranked_ids") is not None:
            results = [{"id": x} for x in raw.get("ranked_ids") or []]
        if results is None and raw.get("candidates") is not None:
            scored = resolve_entities(
                query_name=str(raw.get("query") or raw.get("query_name") or ""),
                candidates=list(raw.get("candidates") or []),
                query_lon=raw.get("lon"),
                query_lat=raw.get("lat"),
            )
            results = [
                {"id": c.get("entity_id") or c.get("id")}
                for c in (scored.get("matches") or [])
                if isinstance(c, Mapping)
            ]
        prepared.append({
            "query_id": raw.get("query_id") or raw.get("case_id") or raw.get("id"),
            "expected_ids": raw.get("expected_ids") or raw.get("relevant_ids") or [],
            "results": results or [],
        })
    suite = evaluate_suite(prepared, ks=ks)
    return {
        "ok": True,
        "suite": suite,
        "case_count": len(prepared),
        "membership_invented": False,
        "merges_invented": False,
        "live_ab": False,
        "note": (
            "Entity resolution eval only — fixture MRR/hit@k; does not "
            "invent membership or merges."
        ),
    }
