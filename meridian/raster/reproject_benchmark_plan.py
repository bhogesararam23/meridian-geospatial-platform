"""Raster reproject benchmark planning: Rust vs GDAL framing (research).

Records caller-supplied timings without inventing speedups or adopting
native terrain over GDAL for production COG.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_reproject_benchmark(
        *,
        asset_id: str,
        candidates: Sequence[Mapping],
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Score caller-supplied reproject backend timings.

    Each candidate: ``{backend, mean_ms, equal_pixels?}`` where backend
    is typically ``gdal`` or ``rust_research``.
    """
    if not str(asset_id).strip():
        raise ValueError("asset_id required")
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    rows: list[dict[str, object]] = []
    baseline_ms: float | None = None
    for raw in candidates:
        if not isinstance(raw, Mapping):
            continue
        backend = str(raw.get("backend") or raw.get("id") or "").strip().lower()
        if not backend:
            continue
        try:
            ms = float(raw["mean_ms"]) if raw.get("mean_ms") is not None else None
        except (TypeError, ValueError):
            ms = None
        if backend == "gdal" and ms is not None:
            baseline_ms = ms
        rows.append({
            "backend": backend,
            "mean_ms": ms,
            "equal_pixels": raw.get("equal_pixels"),
            "speedup": None,
        })
    for row in rows:
        row_ms = row["mean_ms"]
        if baseline_ms and isinstance(row_ms, float) and row_ms > 0:
            row["speedup"] = baseline_ms / row_ms
    winner: dict[str, object] | None = None
    winner_speed = float("-inf")
    for row in rows:
        if row["backend"] == "gdal":
            continue
        sp = row.get("speedup")
        if (
            isinstance(sp, float)
            and sp >= 1.2
            and row.get("equal_pixels") is True
            and refs
        ):
            if sp > winner_speed:
                winner_speed = sp
                winner = {"backend": row["backend"], "speedup": sp}
    return {
        "ok": True,
        "asset_id": str(asset_id),
        "candidates": rows,
        "baseline_ms": baseline_ms,
        "evidence_refs": refs,
        "winner": winner,
        "prefer_gdal": True,
        "production_backend": "gdal",
        "speedups_invented": False,
        "note": (
            "Reproject benchmark plan only — prefer GDAL for production "
            "COG; winner null without measured speedup + equal_pixels + "
            "refs; does not invent timings."
        ),
    }
