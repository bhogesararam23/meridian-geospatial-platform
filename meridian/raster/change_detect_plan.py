"""Temporal raster change-detection job planning (research).

Plans windowed pairwise compares between two COG epochs over a lon/lat
AOI without loading full rasters into memory. Does not invent pixel
deltas or run GDAL.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .mosaic_plan import build_mosaic_plan


KNOWN_METHODS = (
    "diff",
    "abs_diff",
    "relative_diff",
    "threshold_mask",
)


def plan_change_detection(
        *,
        baseline_asset_id: str,
        compare_asset_id: str,
        west: float,
        south: float,
        east: float,
        north: float,
        method: str = "abs_diff",
        threshold: float | None = None,
        band: int = 1,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        out_size: int = 64,
) -> dict:
    """Emit window jobs comparing two raster epochs over a bbox."""
    if not str(baseline_asset_id).strip() or not str(compare_asset_id).strip():
        raise ValueError("baseline_asset_id and compare_asset_id required")
    if baseline_asset_id == compare_asset_id:
        raise ValueError("compare_asset_id must differ from baseline")
    if method not in KNOWN_METHODS:
        raise ValueError(f"method must be one of {KNOWN_METHODS}")
    if method == "threshold_mask" and threshold is None:
        raise ValueError("threshold required for threshold_mask")
    if band < 1:
        raise ValueError("band must be >= 1")

    base = build_mosaic_plan(
        west, south, east, north,
        tile_deg=tile_deg,
        max_windows=max_windows,
        band=band,
        out_size=out_size,
    )
    if not base.get("ok"):
        return {
            "ok": False,
            "error": base.get("error"),
            "job_count": 0,
            "jobs": [],
            "mosaic": base,
            "executed": False,
            "note": "Change-detection plan rejected — mosaic window plan failed",
        }

    jobs = []
    for w in base.get("jobs") or []:
        if not isinstance(w, Mapping):
            continue
        jobs.append({
            "job_id": (
                f"chg-{baseline_asset_id}-{compare_asset_id}-"
                f"{w.get('ix')}-{w.get('iy')}"
            ),
            "baseline_asset_id": str(baseline_asset_id),
            "compare_asset_id": str(compare_asset_id),
            "west": w["west"],
            "south": w["south"],
            "east": w["east"],
            "north": w["north"],
            "ix": w.get("ix"),
            "iy": w.get("iy"),
            "method": method,
            "threshold": threshold,
            "band": int(band),
            "out_size": int(out_size),
            "kind": "change_detect_window",
        })
    return {
        "ok": True,
        "baseline_asset_id": str(baseline_asset_id),
        "compare_asset_id": str(compare_asset_id),
        "method": method,
        "threshold": threshold,
        "band": int(band),
        "bounds": [west, south, east, north],
        "tile_deg": float(tile_deg),
        "job_count": len(jobs),
        "jobs": jobs,
        "executed": False,
        "note": (
            "Change-detection plan only — does not read pixels or claim "
            "detected change; requires admitted COG pair covering the AOI."
        ),
    }


def summarize_change_plan(plan: Mapping) -> dict:
    """Compact rollup for logging / CLI."""
    return {
        "ok": bool(plan.get("ok")),
        "job_count": int(plan.get("job_count") or 0),
        "method": plan.get("method"),
        "baseline_asset_id": plan.get("baseline_asset_id"),
        "compare_asset_id": plan.get("compare_asset_id"),
        "executed": bool(plan.get("executed")),
        "note": plan.get("note"),
    }
