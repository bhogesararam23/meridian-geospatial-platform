"""Hierarchical routing algorithm bakeoff framing (research).

Records caller-supplied CH / ALT / landmark timings without inventing
speedups or enabling production routers.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


CANDIDATES = ("dijkstra", "bidirectional", "alt", "ch", "landmark")


def inventory_bakeoff_candidates() -> dict:
    return {
        "ok": True,
        "candidates": list(CANDIDATES),
        "production_wired": False,
        "note": (
            "Bakeoff inventory only — toy CH/ALT remain research; not "
            "wired into HTTP routers."
        ),
    }


def score_hierarchical_bakeoff(
        *,
        graph_id: str,
        results: Sequence[Mapping],
        min_speedup: float = 1.2,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Score caller-supplied algorithm timings against a Dijkstra baseline.

    Each result: ``{algorithm, mean_ms, queries?, equal_cost?}``.
    Winner stays null without measured speedup + refs + equal_cost.
    """
    if not str(graph_id).strip():
        raise ValueError("graph_id required")
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    rows: list[dict[str, object]] = []
    baseline_ms: float | None = None
    for raw in results:
        if not isinstance(raw, Mapping):
            continue
        algo = str(raw.get("algorithm") or raw.get("id") or "").strip().lower()
        if not algo:
            continue
        mean_ms = raw.get("mean_ms")
        try:
            ms = float(mean_ms) if mean_ms is not None else None
        except (TypeError, ValueError):
            ms = None
        if algo == "dijkstra" and ms is not None:
            baseline_ms = ms
        rows.append({
            "algorithm": algo,
            "mean_ms": ms,
            "queries": raw.get("queries"),
            "equal_cost": raw.get("equal_cost"),
            "speedup": None,
        })
    for row in rows:
        row_ms = row["mean_ms"]
        if baseline_ms and isinstance(row_ms, float) and row_ms > 0:
            row["speedup"] = baseline_ms / row_ms
    winner: dict[str, object] | None = None
    winner_speed = float("-inf")
    for row in rows:
        if row["algorithm"] == "dijkstra":
            continue
        sp = row.get("speedup")
        if (
            isinstance(sp, float)
            and sp >= float(min_speedup)
            and row.get("equal_cost") is True
            and refs
        ):
            if sp > winner_speed:
                winner_speed = sp
                winner = {
                    "algorithm": row["algorithm"],
                    "speedup": sp,
                }
    return {
        "ok": True,
        "graph_id": str(graph_id),
        "results": rows,
        "baseline_ms": baseline_ms,
        "min_speedup": float(min_speedup),
        "evidence_refs": refs,
        "winner": winner,
        "production_wired": False,
        "speedups_invented": False,
        "note": (
            "Hierarchical bakeoff score only — winner null without "
            "measured speedup + equal_cost + evidence_refs; never "
            "production-wires CH/ALT."
        ),
    }
