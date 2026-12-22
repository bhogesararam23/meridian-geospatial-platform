"""Offline reverse-geocode evaluation (fixture-driven).

Scores nearest-place result lists against expected entity ids.
Does not hit PostGIS and does not invent coordinates.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from .relevance_eval import hit_at_k, reciprocal_rank


def evaluate_reverse_case(
        result: Mapping[str, Any] | Sequence[Mapping],
        expected_ids: Sequence[str],
        *,
        ks: Sequence[int] = (1, 3, 5),
) -> dict:
    if isinstance(result, Mapping):
        rows = result.get("results") or result.get("hits") or result.get("places")
        if not isinstance(rows, list):
            rows = []
    else:
        rows = list(result)
    ranked = []
    for r in rows:
        if not isinstance(r, Mapping):
            continue
        eid = r.get("entity_id", r.get("id", r.get("document_id")))
        if eid is not None:
            ranked.append(str(eid))
    exp = [str(x) for x in expected_ids]
    hits = {f"hit@{k}": hit_at_k(ranked, exp, k=int(k)) for k in ks}
    return {
        "ok": True,
        "result_count": len(ranked),
        "expected_count": len(exp),
        "rr": reciprocal_rank(ranked, exp),
        **hits,
        "ranked_ids": ranked[: max(ks) if ks else 5],
        "expected_ids": exp,
    }


def evaluate_reverse_suite(
        cases: Sequence[Mapping[str, Any]],
        *,
        ks: Sequence[int] = (1, 3, 5),
) -> dict:
    rows = []
    for i, case in enumerate(cases):
        if not isinstance(case, Mapping):
            continue
        expected = case.get("expected_ids") or case.get("relevant_ids") or []
        payload = case.get("results")
        if payload is None:
            payload = case
        rep = evaluate_reverse_case(payload, list(expected), ks=ks)
        rep["query_id"] = case.get("query_id", case.get("id", i))
        lon = case.get("lon", case.get("lng"))
        lat = case.get("lat")
        if lon is not None and lat is not None:
            rep["query_point"] = [lon, lat]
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
            "Fixture reverse-geocode relevance only — not live latency "
            "and not production quality claims."
        ),
    }
