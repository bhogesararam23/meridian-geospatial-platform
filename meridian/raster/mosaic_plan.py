"""Bounded mosaic execution plans over COG windows (research).

Builds a sequential job list from ``cog.plan_windows`` without opening
datasets or inventing elevation. Callers execute windows via
``window_stats`` / ``window_for_bounds``.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping

from . import cog as rcog


def build_mosaic_plan(
        west: float,
        south: float,
        east: float,
        north: float,
        *,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        band: int = 1,
        out_size: int = 64,
        resampling: str = "nearest",
) -> dict:
    """Plan sequential windowed reads for a lon/lat mosaic.

    Does not read pixels. ``jobs`` are kwargs suitable for
    ``window_stats`` once a ``path`` is supplied by the caller.
    """
    plan = rcog.plan_windows(
        west, south, east, north,
        tile_deg=tile_deg, max_windows=max_windows)
    if not plan.get("ok"):
        return {
            "ok": False,
            "error": plan.get("error"),
            "jobs": [],
            "job_count": 0,
            "plan": plan,
        }
    jobs = []
    for w in plan.get("windows") or []:
        if not isinstance(w, Mapping):
            continue
        jobs.append({
            "west": w["west"],
            "south": w["south"],
            "east": w["east"],
            "north": w["north"],
            "ix": w.get("ix"),
            "iy": w.get("iy"),
            "band": int(band),
            "out_size": int(out_size),
            "resampling": str(resampling),
        })
    return {
        "ok": True,
        "job_count": len(jobs),
        "jobs": jobs,
        "tile_deg": float(tile_deg),
        "bounds": plan.get("bounds"),
        "note": (
            "Sequential mosaic plan only — execute with window_stats/"
            "window_for_bounds; prefer GDAL for production COG mosaics."
        ),
    }


def attach_path(plan: Mapping[str, Any], path: str) -> dict:
    """Copy a mosaic plan with ``path`` stamped onto every job."""
    if not isinstance(plan, Mapping) or not plan.get("ok"):
        return {
            "ok": False,
            "error": "invalid plan",
            "jobs": [],
            "job_count": 0,
        }
    jobs = []
    for j in plan.get("jobs") or []:
        if not isinstance(j, Mapping):
            continue
        row = dict(j)
        row["path"] = path
        jobs.append(row)
    return {
        "ok": True,
        "job_count": len(jobs),
        "jobs": jobs,
        "path": path,
        "note": plan.get("note"),
    }
