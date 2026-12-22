"""Multilingual place-search relevance evaluation (fixture-based).

Scores caller-supplied query/language cases without inventing
translations or live A/B results.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .relevance_eval import evaluate_suite


def evaluate_multilingual_suite(
        cases: Sequence[Mapping],
        *,
        ks: Sequence[int] = (1, 5, 10),
) -> dict:
    """Evaluate multilingual fixture cases via relevance helpers.

    Each case should include ``query``, ``language``, ``expected_ids``,
    and either ``results``/``hits`` (row mappings with ``id``) or
    ``ranked_ids`` (converted to stub result rows).
    """
    prepared = []
    langs = set()
    for raw in cases:
        if not isinstance(raw, Mapping):
            continue
        lang = str(raw.get("language") or raw.get("lang") or "").strip().lower()
        if lang:
            langs.add(lang)
        results = raw.get("results") or raw.get("hits")
        if results is None and raw.get("ranked_ids") is not None:
            results = [{"id": x} for x in raw.get("ranked_ids") or []]
        prepared.append({
            "query_id": raw.get("case_id") or raw.get("query_id") or raw.get("id"),
            "query": raw.get("query") or raw.get("q"),
            "language": lang or None,
            "expected_ids": raw.get("expected_ids") or raw.get("relevant_ids") or [],
            "results": results or [],
        })
    suite = evaluate_suite(prepared, ks=ks)
    return {
        "ok": True,
        "suite": suite,
        "languages": sorted(langs),
        "language_count": len(langs),
        "case_count": len(prepared),
        "translations_invented": False,
        "live_ab": False,
        "note": (
            "Multilingual relevance eval only — fixture MRR/hit@k; does "
            "not invent translations or live A/B."
        ),
    }
