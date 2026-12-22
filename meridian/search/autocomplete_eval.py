"""Offline autocomplete relevance evaluation (fixture-driven).

Scores suggestion lists against expected entity ids / name prefixes.
Does not hit PostGIS and does not invent live traffic quality claims.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from .relevance_eval import hit_at_k, reciprocal_rank


def _suggestion_ids(doc: Mapping[str, Any] | Sequence[Mapping]) -> list[str]:
    if isinstance(doc, Mapping):
        rows = doc.get("suggestions") or doc.get("results") or doc.get("hits")
        if not isinstance(rows, list):
            rows = []
    else:
        rows = list(doc)
    out = []
    for r in rows:
        if not isinstance(r, Mapping):
            continue
        eid = r.get("entity_id", r.get("id", r.get("document_id")))
        if eid is not None:
            out.append(str(eid))
    return out


def evaluate_autocomplete_case(
        result: Mapping[str, Any] | Sequence[Mapping],
        expected_ids: Sequence[str],
        *,
        ks: Sequence[int] = (1, 3, 5),
) -> dict:
    ranked = _suggestion_ids(result)
    exp = [str(x) for x in expected_ids]
    hits = {f"hit@{k}": hit_at_k(ranked, exp, k=int(k)) for k in ks}
    return {
        "ok": True,
        "suggestion_count": len(ranked),
        "expected_count": len(exp),
        "rr": reciprocal_rank(ranked, exp),
        **hits,
        "ranked_ids": ranked[: max(ks) if ks else 5],
        "expected_ids": exp,
    }


def evaluate_autocomplete_suite(
        cases: Sequence[Mapping[str, Any]],
        *,
        ks: Sequence[int] = (1, 3, 5),
) -> dict:
    rows = []
    for i, case in enumerate(cases):
        if not isinstance(case, Mapping):
            continue
        expected = case.get("expected_ids") or case.get("relevant_ids") or []
        payload = case.get("suggestions")
        if payload is None:
            payload = case
        rep = evaluate_autocomplete_case(payload, list(expected), ks=ks)
        rep["query"] = case.get("query", case.get("q"))
        rep["query_id"] = case.get("query_id", case.get("id", i))
        rows.append(rep)
    n = len(rows)
    mrr = (sum(float(r["rr"]) for r in rows) / n) if n else 0.0
    hit_rates = {
        f"hit@{int(k)}": (sum(1 for r in rows if r.get(f"hit@{int(k)}")) / n
                          if n else 0.0)
        for k in ks
    }
    return {
        "ok": True,
        "case_count": n,
        "mrr": round(mrr, 6),
        "hit_rates": hit_rates,
        "cases": rows,
        "note": (
            "Fixture autocomplete relevance only — not live latency or "
            "production suggestion quality."
        ),
    }
