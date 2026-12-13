"""Windowed terrain derivative job plans (research — no pixel I/O).

Schedules hillshade / slope / aspect window jobs. Prefer GDAL/Rasterio
for production DEM mosaics; this module only plans kwargs and never
invents elevation units.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .mosaic_plan import attach_path, build_mosaic_plan
from .stats_plan import build_stats_plan

KNOWN_KINDS = ("hillshade", "slope", "aspect")


def build_terrain_plan(
        west: float,
        south: float,
        east: float,
        north: float,
        *,
        kind: str = "hillshade",
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        band: int = 1,
        out_size: int = 64,
        azimuth_deg: float = 315.0,
        altitude_deg: float = 45.0,
        inspect_doc: Mapping[str, Any] | None = None,
        require_metadata_qc: bool = False,
) -> dict:
    """Plan sequential terrain-derivative windows for one DEM band.

    Does not open datasets or invent vertical units. Each job is suitable
    for ``terrain`` kernels once ``path`` is attached via ``stamp_paths``.
    """
    k = str(kind).strip().lower()
    if k not in KNOWN_KINDS:
        return {
            "ok": False,
            "error": f"kind must be one of {KNOWN_KINDS}",
            "jobs": [],
            "job_count": 0,
        }
    base = build_stats_plan(
        west, south, east, north,
        tile_deg=tile_deg,
        max_windows=max_windows,
        bands=(int(band),),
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
    jobs = []
    for j in base.get("jobs") or []:
        if not isinstance(j, Mapping):
            continue
        jobs.append({
            **dict(j),
            "kind": k,
            "derivative": k,
            "azimuth_deg": float(azimuth_deg),
            "altitude_deg": float(altitude_deg),
            "job_kind": "terrain_window",
        })
    return {
        "ok": True,
        "job_count": len(jobs),
        "jobs": jobs,
        "derivative": k,
        "band": int(band),
        "azimuth_deg": float(azimuth_deg),
        "altitude_deg": float(altitude_deg),
        "metadata_qc": base.get("metadata_qc"),
        "window_count": base.get("window_count"),
        "note": (
            "Sequential terrain window plan only — execute via Horn "
            "kernels / GDAL; does not invent DEM vertical units or "
            "replace production COG mosaics."
        ),
    }


def stamp_paths(plan: Mapping[str, Any], path: str) -> dict:
    """Attach a DEM/COG path to every terrain job."""
    return attach_path(plan, path)


def summarize_plan(plan: Mapping[str, Any]) -> dict:
    if not isinstance(plan, Mapping):
        return {"ok": False, "error": "invalid plan"}
    return {
        "ok": bool(plan.get("ok")),
        "job_count": int(plan.get("job_count") or 0),
        "derivative": plan.get("derivative"),
        "window_count": plan.get("window_count"),
        "error": plan.get("error"),
    }
