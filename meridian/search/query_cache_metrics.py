"""QueryCache hit-rate evaluation over caller-supplied samples.

Measures user-facing cache effectiveness without inventing live A/B
timings or enabling TTL by default (default TTL remains 0).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def summarize_cache_samples(samples: Sequence[Mapping]) -> dict:
    """Aggregate hit/miss/bypass samples from a caller capture.

    Each sample: ``{kind, outcome}`` where outcome ∈ hit|miss|bypass|error.
    """
    if not isinstance(samples, (list, tuple)):
        raise ValueError("samples must be a sequence")
    counts = {"hit": 0, "miss": 0, "bypass": 0, "error": 0, "other": 0}
    by_kind: dict[str, dict[str, int]] = {}
    for raw in samples:
        if not isinstance(raw, Mapping):
            counts["other"] += 1
            continue
        kind = str(raw.get("kind") or "unknown")
        outcome = str(raw.get("outcome") or "").strip().lower()
        if outcome not in counts:
            outcome = "other"
        counts[outcome] = counts.get(outcome, 0) + 1
        bucket = by_kind.setdefault(
            kind, {"hit": 0, "miss": 0, "bypass": 0, "error": 0, "other": 0})
        bucket[outcome] = bucket.get(outcome, 0) + 1
    total = sum(counts.values())
    decided = counts["hit"] + counts["miss"]
    hit_rate = (counts["hit"] / decided) if decided else None
    return {
        "ok": True,
        "sample_count": total,
        "counts": counts,
        "by_kind": by_kind,
        "hit_rate": hit_rate,
        "ttl_default": 0,
        "invented_timings": False,
        "note": (
            "Cache metrics from caller samples only — does not invent live "
            "A/B; QueryCache TTL default stays 0 until explicitly enabled."
        ),
    }


def gate_cache_enablement(
        summary: Mapping,
        *,
        min_samples: int = 100,
        min_hit_rate: float = 0.2,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Refuse TTL enablement without sample volume + hit-rate + refs."""
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    n = int(summary.get("sample_count") or 0)
    hr = summary.get("hit_rate")
    hr_ok = hr is not None and float(hr) >= float(min_hit_rate)
    allowed = n >= int(min_samples) and hr_ok and bool(refs)
    return {
        "ok": True,
        "allowed": allowed,
        "ttl_default_remains_zero": True,
        "sample_count": n,
        "hit_rate": hr,
        "min_samples": int(min_samples),
        "min_hit_rate": float(min_hit_rate),
        "evidence_refs": refs,
        "reason": (
            None if allowed else
            "need min_samples + hit_rate + evidence_refs"
        ),
        "note": (
            "Even when allowed, TTL stays opt-in via "
            "MERIDIAN_SEARCH_QUERY_CACHE_TTL — default remains 0."
        ),
    }
