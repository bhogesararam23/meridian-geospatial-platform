"""Windowed NDVI job plans (research — no pixel I/O).

Schedules red/NIR window pairs for NDVI. Prefer GDAL/Rasterio for
production multi-band COGs; this module only plans kwargs and never
invents reflectance calibration.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping

from .mosaic_plan import attach_path
from .stats_plan import build_stats_plan


def build_ndvi_plan(
        west: float,
        south: float,
        east: float,
        north: float,
        *,
        red_band: int = 1,
        nir_band: int = 2,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        out_size: int = 64,
        inspect_doc: Mapping[str, Any] | None = None,
        require_metadata_qc: bool = False,
) -> dict:
    """Plan sequential NDVI windows over red/NIR band indices.

    Does not open datasets or invent reflectance scale/offset. Jobs are
    kwargs for windowed reads + ``indices.ndvi`` once paths are stamped.
    """
    if int(red_band) < 1 or int(nir_band) < 1:
        return {
            "ok": False,
            "error": "red_band and nir_band must be >= 1",
            "jobs": [],
            "job_count": 0,
        }
    if int(red_band) == int(nir_band):
        return {
            "ok": False,
            "error": "red_band and nir_band must differ",
            "jobs": [],
            "job_count": 0,
        }
    base = build_stats_plan(
        west, south, east, north,
        tile_deg=tile_deg,
        max_windows=max_windows,
        bands=(int(red_band), int(nir_band)),
        metrics=("count",),
        out_size=out_size,
        resampling="bilinear",
        inspect_doc=inspect_doc,
        require_metadata_qc=require_metadata_qc,
    )
    if not base.get("ok"):
        return {
            "ok": False,
            "error": base.get("error"),
            "metadata_qc": base.get("metadata_qc"),
            "jobs": [],
            "job_count": 0,
            "stats_plan": base,
        }
    # Collapse dual-band stats jobs into one NDVI job per window.
    by_window: dict[tuple, dict] = {}
    for j in base.get("jobs") or []:
        if not isinstance(j, Mapping):
            continue
        key = (
            j.get("west"), j.get("south"), j.get("east"), j.get("north"),
            j.get("out_size"),
        )
        row = by_window.setdefault(key, {
            "west": j.get("west"),
            "south": j.get("south"),
            "east": j.get("east"),
            "north": j.get("north"),
            "out_size": j.get("out_size"),
            "resampling": j.get("resampling"),
            "red_band": int(red_band),
            "nir_band": int(nir_band),
            "kind": "ndvi_window",
        })
        # keep first window attrs
        _ = row
    jobs = list(by_window.values())
    return {
        "ok": True,
        "job_count": len(jobs),
        "jobs": jobs,
        "red_band": int(red_band),
        "nir_band": int(nir_band),
        "metadata_qc": base.get("metadata_qc"),
        "window_count": len(jobs),
        "note": (
            "Sequential NDVI window plan only — execute via indices.ndvi "
            "after windowed reads; does not invent reflectance calibration "
            "or replace GDAL multi-band COG workflows."
        ),
    }


def stamp_paths(plan: Mapping[str, Any], path: str) -> dict:
    return attach_path(plan, path)


def summarize_plan(plan: Mapping[str, Any]) -> dict:
    if not isinstance(plan, Mapping):
        return {"ok": False, "error": "invalid plan"}
    return {
        "ok": bool(plan.get("ok")),
        "job_count": int(plan.get("job_count") or 0),
        "red_band": plan.get("red_band"),
        "nir_band": plan.get("nir_band"),
        "error": plan.get("error"),
    }
