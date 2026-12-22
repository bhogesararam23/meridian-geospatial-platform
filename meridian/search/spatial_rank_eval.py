"""Spatial ranking relevance evaluation over caller-supplied samples.

Measures geographic rank quality without inventing live A/B or place
membership. Pair with relevance_eval for text MRR.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def evaluate_spatial_rank_case(case: Mapping) -> dict:
    """Score one spatial-rank case from expected vs observed ordered ids.

    Case shape: ``{case_id, expected_ids: [...], observed_ids: [...]}``.
    """
    if not isinstance(case, Mapping):
        raise ValueError("case must be a mapping")
    cid = str(case.get("case_id") or case.get("id") or "").strip() or None
    expected = [str(x) for x in (case.get("expected_ids") or []) if str(x)]
    observed = [str(x) for x in (case.get("observed_ids") or []) if str(x)]
    if not expected:
        return {
            "ok": False,
            "case_id": cid,
            "reason": "expected_ids required",
            "invented": False,
        }
    hits: list[tuple[int, str]] = []
    for i, oid in enumerate(observed):
        if oid in expected:
            hits.append((i + 1, oid))
    reciprocal = 0.0
    if hits:
        reciprocal = 1.0 / float(hits[0][0])
    hit_at_1 = bool(observed) and observed[0] in expected
    hit_at_5 = any(rank <= 5 for rank, _oid in hits)
    return {
        "ok": True,
        "case_id": cid,
        "expected_count": len(expected),
        "observed_count": len(observed),
        "hit_count": len(hits),
        "hit_at_1": hit_at_1,
        "hit_at_5": hit_at_5,
        "mrr": reciprocal,
        "invented": False,
    }


def evaluate_spatial_rank_suite(cases: Sequence[Mapping]) -> dict:
    """Aggregate spatial-rank cases into mean MRR / hit rates."""
    rows = []
    for c in cases:
        rows.append(evaluate_spatial_rank_case(c))
    ok_rows = [r for r in rows if r.get("ok")]
    n = len(ok_rows)
    mean_mrr = (
        sum(float(r["mrr"]) for r in ok_rows) / n if n else None
    )
    hit1 = (
        sum(1 for r in ok_rows if r.get("hit_at_1")) / n if n else None
    )
    hit5 = (
        sum(1 for r in ok_rows if r.get("hit_at_5")) / n if n else None
    )
    return {
        "ok": True,
        "case_count": n,
        "failed_count": len(rows) - n,
        "mean_mrr": mean_mrr,
        "hit_at_1": hit1,
        "hit_at_5": hit5,
        "cases": rows,
        "invented": False,
        "note": (
            "Spatial rank eval from caller fixtures only — not live A/B; "
            "does not invent place membership."
        ),
    }
