"""CAS artifact integrity sampling plans (no silent deletes).

Plans which digests to verify for recovery_evidence without inventing
sample_ok outcomes or purging leftovers.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_integrity_sample(
        digests: Sequence[str],
        *,
        sample_limit: int = 32,
        store_root: str = "data/archive",
) -> dict:
    """Select a bounded digest sample for integrity probing."""
    if sample_limit < 1:
        raise ValueError("sample_limit must be >= 1")
    cleaned = []
    seen = set()
    for raw in digests:
        dig = str(raw).removeprefix("sha256:").strip().lower()
        if not dig or dig in seen:
            continue
        if any(c not in "0123456789abcdef" for c in dig) or len(dig) < 4:
            continue
        seen.add(dig)
        cleaned.append(dig)
    truncated = len(cleaned) > sample_limit
    sample = cleaned[:sample_limit]
    return {
        "ok": True,
        "store_root": str(store_root),
        "input_count": len(list(digests)),
        "eligible_count": len(cleaned),
        "sample_limit": int(sample_limit),
        "sample": sample,
        "sample_count": len(sample),
        "truncated": truncated,
        "sample_ok": None,
        "executed": False,
        "deletes": False,
        "note": (
            "Integrity sample plan only — does not hash blobs or set "
            "sample_ok; never deletes leftovers (use purge_tmp after review)."
        ),
    }


def score_integrity_sample(plan: Mapping, evidence: Mapping) -> dict:
    """Score caller-supplied per-digest outcomes; refuse invented complete."""
    ev = dict(evidence or {})
    sample = list(plan.get("sample") or [])
    missing = []
    bad = []
    for dig in sample:
        row = ev.get(dig)
        if row is True or (isinstance(row, Mapping) and row.get("ok") is True):
            continue
        if row is False or (isinstance(row, Mapping) and row.get("ok") is False):
            bad.append(dig)
            continue
        missing.append(dig)
    sample_ok = len(missing) == 0 and len(bad) == 0 and len(sample) > 0
    return {
        "ok": sample_ok,
        "complete": sample_ok,
        "sample_ok": sample_ok if len(sample) > 0 else None,
        "missing": missing,
        "failed": bad,
        "deletes": False,
        "note": (
            "Evidence score only — inventory alone is insufficient; "
            "sample_ok requires explicit per-digest probe results."
        ),
    }
