"""Resource quota planning for distributed workers (no enforcement bus).

Computes per-source concurrency and byte budgets for acquire / raster /
tile jobs. Does not admit datasets and does not talk to Kafka/NATS/gRPC.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_source_quotas(
        sources: Sequence[Mapping],
        *,
        global_inflight: int = 8,
        default_per_source: int = 2,
        default_bytes_per_sec: float | None = None,
) -> dict:
    """Emit quota rows for each source / dataset id.

    Each source: ``{dataset_id|source_id, max_inflight?, bytes_per_sec?}``.
    """
    if global_inflight < 1:
        raise ValueError("global_inflight must be >= 1")
    if default_per_source < 1:
        raise ValueError("default_per_source must be >= 1")
    rows = []
    total_caps = 0
    for s in sources:
        if not isinstance(s, Mapping):
            continue
        sid = str(s.get("dataset_id") or s.get("source_id") or "").strip()
        if not sid:
            continue
        try:
            cap = int(s.get("max_inflight") or default_per_source)
        except (TypeError, ValueError):
            cap = default_per_source
        if cap < 1:
            cap = 1
        bps = s.get("bytes_per_sec", default_bytes_per_sec)
        if bps is not None:
            try:
                bps = float(bps)
            except (TypeError, ValueError):
                bps = default_bytes_per_sec
        rows.append({
            "dataset_id": sid,
            "max_inflight": cap,
            "bytes_per_sec": bps,
        })
        total_caps += cap
    return {
        "ok": True,
        "global_inflight": global_inflight,
        "source_count": len(rows),
        "sum_source_caps": total_caps,
        "effective_global_cap": min(global_inflight, total_caps) if rows else 0,
        "sources": rows,
        "note": (
            "Quota plan only — callers enforce via AcquireScheduler "
            "max_inflight / rate tables; does not authorize datasets."
        ),
    }
