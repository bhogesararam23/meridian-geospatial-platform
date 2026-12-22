"""Native engine parallel execution planning (no SIMD/C++ scaffolds).

Plans worker-count and chunking for meridian-geo batch ops without
inventing speedups or adopting fashion-driven runtimes.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .native_batch_plan import plan_engine_batch


def plan_parallel_batch(
        ops: Sequence[str],
        *,
        max_workers: int = 4,
        chunk_size: int = 1,
        allow_research: bool = False,
) -> dict:
    """Frame a parallel batch over validated native ops."""
    if max_workers < 1:
        raise ValueError("max_workers must be >= 1")
    if chunk_size < 1:
        raise ValueError("chunk_size must be >= 1")
    batch = plan_engine_batch(
        ops, allow_research=allow_research, max_ops=256)
    accepted = list(batch.get("accepted") or [])
    chunks: list = []
    for i in range(0, len(accepted), chunk_size):
        piece = accepted[i:i + chunk_size]
        chunks.append({
            "chunk_id": f"c{len(chunks):04d}",
            "ops": piece,
            "op_count": len(piece),
        })
    # Cap scheduled workers to chunk count
    workers = min(int(max_workers), max(1, len(chunks))) if chunks else 0
    return {
        "ok": bool(batch.get("ok")),
        "batch": batch,
        "chunk_count": len(chunks),
        "chunks": chunks,
        "max_workers": int(max_workers),
        "scheduled_workers": workers,
        "chunk_size": int(chunk_size),
        "simd_adopted": False,
        "cxx_scaffold": False,
        "executed": False,
        "note": (
            "Native parallel plan only — does not invoke meridian-geo, "
            "adopt SIMD/C++, or invent wall-clock speedups."
        ),
    }


def score_parallel_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Require per-chunk digests before claiming parallel batch complete."""
    ev = dict(evidence or {})
    missing = []
    for ch in plan.get("chunks") or []:
        if not isinstance(ch, Mapping):
            continue
        cid = str(ch.get("chunk_id") or "")
        if ev.get(cid) in (None, "", False):
            missing.append(cid)
    return {
        "ok": len(missing) == 0 and int(plan.get("chunk_count") or 0) > 0,
        "complete": len(missing) == 0 and int(plan.get("chunk_count") or 0) > 0,
        "missing_chunks": missing,
        "simd_adopted": False,
        "note": (
            "Evidence score only — does not invent timings or enable "
            "research routers in production."
        ),
    }
