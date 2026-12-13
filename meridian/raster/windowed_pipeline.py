"""Windowed raster pipeline composition (offline planning).

Composes pyramid / reproject / change-detect plans for windowed
processing without inventing DEM values or activating products.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .pyramid_plan import plan_pyramid_levels, plan_pyramid_jobs
from .reproject_plan import plan_reproject
from .change_detect_plan import plan_change_detection


def plan_windowed_pipeline(
        *,
        asset_id: str,
        west: float,
        south: float,
        east: float,
        north: float,
        width: int,
        height: int,
        source_crs: str | None = None,
        target_crs: str | None = None,
        build_pyramid: bool = True,
        change_pair: Mapping | None = None,
        resampling: str = "bilinear",
) -> dict:
    """Plan windowed raster work over an AOI.

    Optional reproject (requires source_crs+target_crs) → pyramid levels
    → change detection pair. Never invents elevations.
    """
    if not str(asset_id).strip():
        raise ValueError("asset_id required")
    reproj = None
    if source_crs and target_crs:
        reproj = plan_reproject(
            asset_id=asset_id,
            source_crs=str(source_crs),
            target_crs=str(target_crs),
            west=float(west),
            south=float(south),
            east=float(east),
            north=float(north),
            resampling=resampling,
        )
    pyramid = None
    pyramid_jobs = None
    if build_pyramid:
        pyramid = plan_pyramid_levels(
            asset_id=asset_id,
            width=int(width),
            height=int(height),
        )
        pyramid_jobs = plan_pyramid_jobs(
            asset_id=asset_id,
            width=int(width),
            height=int(height),
            resampling="average",
        )
    change = None
    if change_pair is not None:
        change = plan_change_detection(
            baseline_asset_id=str(change_pair.get("before_id") or change_pair.get("baseline_asset_id") or ""),
            compare_asset_id=str(change_pair.get("after_id") or change_pair.get("compare_asset_id") or ""),
            west=float(west),
            south=float(south),
            east=float(east),
            north=float(north),
        )
    return {
        "ok": True,
        "asset_id": str(asset_id),
        "bbox": [float(west), float(south), float(east), float(north)],
        "reproject": reproj,
        "pyramid": pyramid,
        "pyramid_jobs": pyramid_jobs,
        "change_detect": change,
        "executed": False,
        "built": False,
        "elevations_invented": False,
        "product_activated": False,
        "note": (
            "Windowed raster pipeline plan only — prefers GDAL/Rasterio "
            "for production COG; does not invent elevations or activate "
            "products."
        ),
    }
