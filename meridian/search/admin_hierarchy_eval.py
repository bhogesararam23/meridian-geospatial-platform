"""Administrative hierarchy search evaluation (fixture-based).

Scores caller-supplied admin-path ranking cases without inventing
membership or translations.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .relevance_eval import evaluate_suite


def evaluate_admin_hierarchy_suite(
        cases: Sequence[Mapping],
        *,
        ks: Sequence[int] = (1, 5),
) -> dict:
    """Evaluate admin-hierarchy fixture cases.

    Each case needs ``expected_ids`` and ``ranked_ids`` or ``results``.
    Admin membership must be caller-supplied — never invented here.
    """
    prepared = []
    for raw in cases:
        if not isinstance(raw, Mapping):
            continue
        results = raw.get("results") or raw.get("hits")
        if results is None and raw.get("ranked_ids") is not None:
            results = [{"id": x} for x in raw.get("ranked_ids") or []]
        prepared.append({
            "query_id": raw.get("query_id") or raw.get("case_id") or raw.get("id"),
            "expected_ids": raw.get("expected_ids") or raw.get("relevant_ids") or [],
            "results": results or [],
            "admin_codes": raw.get("admin_codes"),
        })
    suite = evaluate_suite(prepared, ks=ks)
    return {
        "ok": True,
        "suite": suite,
        "case_count": len(prepared),
        "membership_invented": False,
        "translations_invented": False,
        "live_ab": False,
        "note": (
            "Admin hierarchy eval only — fixture MRR/hit@k; does not invent "
            "membership or translations; pair with admin_hierarchy helpers."
        ),
    }
