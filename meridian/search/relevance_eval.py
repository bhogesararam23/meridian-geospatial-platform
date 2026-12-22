"""Offline search relevance evaluation (fixture-driven).

Scores ranked result lists against expected entity ids. Does not invent
relevance judgments or scrape live user traffic.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence


def _ids(results: Sequence[Mapping] | None) -> list[str]:
    out = []
    for r in results or []:
        if not isinstance(r, Mapping):
            continue
        eid = r.get("entity_id", r.get("id", r.get("document_id")))
        if eid is None:
            continue
        out.append(str(eid))
    return out


def hit_at_k(ranked_ids: Sequence[str], expected_ids: Sequence[str], *, k: int) -> bool:
    """True when any expected id appears in the first ``k`` ranked results."""
    if k < 1:
        raise ValueError("k must be >= 1")
    want = {str(x) for x in expected_ids}
    if not want:
        return False
    return any(rid in want for rid in list(ranked_ids)[:k])


def reciprocal_rank(ranked_ids: Sequence[str], expected_ids: Sequence[str]) -> float:
    """MRR contribution for one query (0 if none of expected appear)."""
    want = {str(x) for x in expected_ids}
    if not want:
        return 0.0
    for i, rid in enumerate(ranked_ids, start=1):
        if rid in want:
            return 1.0 / float(i)
    return 0.0


def evaluate_query(
        result: Mapping[str, Any] | Sequence[Mapping],
        expected_ids: Sequence[str],
        *,
        ks: Sequence[int] = (1, 5, 10),
) -> dict:
    """Score one query's ranked hits."""
    if isinstance(result, Mapping):
        rows = result.get("results") or result.get("hits") or result.get("documents")
        if not isinstance(rows, list):
            rows = []
    else:
        rows = list(result)
    ranked = _ids(rows)
    exp = [str(x) for x in expected_ids]
    hits = {f"hit@{k}": hit_at_k(ranked, exp, k=int(k)) for k in ks}
    return {
        "ok": True,
        "ranked_count": len(ranked),
        "expected_count": len(exp),
        "rr": reciprocal_rank(ranked, exp),
        **hits,
        "ranked_ids": ranked[: max(ks) if ks else 10],
        "expected_ids": exp,
    }


def evaluate_suite(
        cases: Sequence[Mapping[str, Any]],
        *,
        ks: Sequence[int] = (1, 5, 10),
) -> dict:
    """Aggregate many fixture cases.

    Each case: ``{query_id?, expected_ids, results|hits}``.
    """
    rows = []
    for i, case in enumerate(cases):
        if not isinstance(case, Mapping):
            continue
        expected = case.get("expected_ids") or case.get("relevant_ids") or []
        payload = case.get("results")
        if payload is None:
            payload = case
        rep = evaluate_query(payload, list(expected), ks=ks)
        rep["query_id"] = case.get("query_id", case.get("id", i))
        rows.append(rep)
    n = len(rows)
    mrr = (sum(float(r["rr"]) for r in rows) / n) if n else 0.0
    hit_rates = {}
    for k in ks:
        key = f"hit@{int(k)}"
        hit_rates[key] = (
            sum(1 for r in rows if r.get(key)) / n if n else 0.0
        )
    return {
        "ok": True,
        "case_count": n,
        "mrr": round(mrr, 6),
        "hit_rates": hit_rates,
        "cases": rows,
        "note": (
            "Fixture relevance only — not live A/B traffic and not a claim "
            "of production search quality."
        ),
    }
