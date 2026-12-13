"""Raster reprojection / resampling job planning (research).

Plans windowed reproject jobs for COG assets. Prefer GDAL warp for
production; this module does not invent CRS transforms or run GDAL.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .mosaic_plan import build_mosaic_plan


KNOWN_RESAMPLING = (
    "nearest", "bilinear", "cubic", "cubicspline", "lanczos", "average",
)


def plan_reproject(
        *,
        asset_id: str,
        source_crs: str,
        target_crs: str,
        west: float,
        south: float,
        east: float,
        north: float,
        resampling: str = "bilinear",
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        out_size: int = 256,
) -> dict:
    """Emit windowed reproject jobs over a lon/lat AOI."""
    if not str(asset_id).strip():
        raise ValueError("asset_id required")
    if not str(source_crs).strip() or not str(target_crs).strip():
        raise ValueError("source_crs and target_crs required")
    if source_crs == target_crs:
        raise ValueError("target_crs must differ from source_crs")
    if resampling not in KNOWN_RESAMPLING:
        raise ValueError(f"resampling must be one of {KNOWN_RESAMPLING}")

    base = build_mosaic_plan(
        west, south, east, north,
        tile_deg=tile_deg,
        max_windows=max_windows,
        out_size=out_size,
        resampling=resampling,
    )
    if not base.get("ok"):
        return {
            "ok": False,
            "error": base.get("error"),
            "job_count": 0,
            "jobs": [],
            "executed": False,
            "note": "Reproject plan rejected — mosaic window plan failed",
        }
    jobs = []
    for w in base.get("jobs") or []:
        if not isinstance(w, Mapping):
            continue
        jobs.append({
            "job_id": f"repro-{asset_id}-{w.get('ix')}-{w.get('iy')}",
            "asset_id": str(asset_id),
            "source_crs": str(source_crs),
            "target_crs": str(target_crs),
            "west": w["west"],
            "south": w["south"],
            "east": w["east"],
            "north": w["north"],
            "ix": w.get("ix"),
            "iy": w.get("iy"),
            "resampling": resampling,
            "out_size": int(out_size),
            "kind": "reproject_window",
        })
    return {
        "ok": True,
        "asset_id": str(asset_id),
        "source_crs": str(source_crs),
        "target_crs": str(target_crs),
        "resampling": resampling,
        "job_count": len(jobs),
        "jobs": jobs,
        "executed": False,
        "note": (
            "Reproject plan only — prefer GDAL gdalwarp / rasterio.warp for "
            "execution; does not invent CRS definitions."
        ),
    }
