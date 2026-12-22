"""User-facing search latency evaluation (fixture / caller timings).

Aggregates caller-supplied latency samples for autocomplete/search/
reverse. Does not invent timings or claim live A/B results.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def summarize_latencies(
        samples: Sequence[Mapping],
        *,
        budget_ms: float | None = None,
) -> dict:
    """Summarize ``{kind, latency_ms, ok?}`` samples."""
    by_kind: dict[str, list[float]] = {}
    errors = 0
    for raw in samples:
        if not isinstance(raw, Mapping):
            continue
        kind = str(raw.get("kind") or "unknown").strip().lower()
        lat_raw = raw.get("latency_ms")
        if lat_raw is None:
            continue
        try:
            lat = float(lat_raw)
        except (TypeError, ValueError):
            continue
        if lat < 0:
            continue
        if raw.get("ok") is False:
            errors += 1
        by_kind.setdefault(kind, []).append(lat)

    def _pct(vals: list[float], p: float) -> float | None:
        if not vals:
            return None
        s = sorted(vals)
        idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
        return s[idx]

    kinds = []
    all_vals: list[float] = []
    for kind, vals in sorted(by_kind.items()):
        all_vals.extend(vals)
        over = None
        if budget_ms is not None:
            over = sum(1 for v in vals if v > float(budget_ms))
        kinds.append({
            "kind": kind,
            "count": len(vals),
            "p50_ms": _pct(vals, 50),
            "p95_ms": _pct(vals, 95),
            "max_ms": max(vals) if vals else None,
            "over_budget_count": over,
        })
    return {
        "ok": True,
        "sample_count": len(all_vals),
        "error_count": errors,
        "budget_ms": budget_ms,
        "p50_ms": _pct(all_vals, 50),
        "p95_ms": _pct(all_vals, 95),
        "kinds": kinds,
        "note": (
            "Caller-supplied latency samples only — not live A/B or "
            "synthetic kernel microbench substitution for UX latency."
        ),
    }
