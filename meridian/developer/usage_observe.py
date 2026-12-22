"""API usage observability helpers for developer traffic (offline).

Aggregates caller-supplied request samples into rate/error summaries.
Does not scrape gateways or invent traffic.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def summarize_usage(
        samples: Sequence[Mapping],
        *,
        window_label: str = "caller_window",
) -> dict:
    """Summarize request samples: ``{path, status, latency_ms?}``."""
    by_path: dict[str, dict] = {}
    total = 0
    errors = 0
    latencies: list[float] = []
    for raw in samples:
        if not isinstance(raw, Mapping):
            continue
        path = str(raw.get("path") or raw.get("route") or "").strip() or "unknown"
        try:
            status = int(raw.get("status") or 0)
        except (TypeError, ValueError):
            status = 0
        total += 1
        if status >= 400 or status == 0:
            errors += 1
        bucket = by_path.setdefault(path, {
            "path": path, "count": 0, "errors": 0, "latencies_ms": [],
        })
        bucket["count"] += 1
        if status >= 400 or status == 0:
            bucket["errors"] += 1
        try:
            lat = float(raw.get("latency_ms"))
        except (TypeError, ValueError):
            lat = None
        if lat is not None and lat >= 0:
            latencies.append(lat)
            bucket["latencies_ms"].append(lat)

    def _p50(vals: list[float]) -> float | None:
        if not vals:
            return None
        s = sorted(vals)
        return s[len(s) // 2]

    paths = []
    for b in sorted(by_path.values(), key=lambda x: (-x["count"], x["path"])):
        paths.append({
            "path": b["path"],
            "count": b["count"],
            "errors": b["errors"],
            "error_rate": (b["errors"] / b["count"]) if b["count"] else None,
            "latency_ms_p50": _p50(b["latencies_ms"]),
        })
    return {
        "ok": True,
        "window_label": str(window_label),
        "sample_count": total,
        "error_count": errors,
        "error_rate": (errors / total) if total else None,
        "latency_ms_p50": _p50(latencies),
        "paths": paths,
        "pii_invented": False,
        "traffic_invented": False,
        "note": (
            "Caller-supplied usage samples only — not live gateway scrape "
            "or billing metering."
        ),
    }


def gate_usage_dashboard(
        summary: Mapping,
        *,
        min_samples: int = 50,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Refuse publishing an external usage dashboard without samples + refs."""
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    n = int(summary.get("sample_count") or 0)
    allowed = n >= int(min_samples) and bool(refs)
    return {
        "ok": True,
        "allowed": allowed,
        "published": False,
        "sample_count": n,
        "min_samples": int(min_samples),
        "evidence_refs": refs,
        "reason": (
            None if allowed else "need min_samples + evidence_refs"
        ),
        "note": (
            "Even when allowed, published stays false — owner must approve "
            "any external usage dashboard."
        ),
    }
