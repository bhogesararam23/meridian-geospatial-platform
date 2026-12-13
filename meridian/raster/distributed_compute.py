"""Distributed raster compute plans over geographic regions.

Fans windowed terrain/change/reproject/mosaic jobs across AOIs so a
global DEM need not fit in one process. Prefer GDAL for execution.
"""
from __future__ import annotations

from .change_detect_plan import plan_change_detection
from .ndvi_plan import build_ndvi_plan
from .region_jobs import plan_region_raster_jobs
from .reproject_plan import plan_reproject
from .temporal_catalogue import inventory_temporal_assets, plan_temporal_pairs
from .terrain_plan import build_terrain_plan
from .vegetation_catalogue import inventory_vegetation_indices


KNOWN = (
    "terrain", "change_detect", "reproject", "region_mosaic", "ndvi",
    "temporal_pairs",
)


def plan_distributed_raster(
        *,
        kind: str,
        west: float,
        south: float,
        east: float,
        north: float,
        base_zoom: int = 6,
        max_regions: int = 256,
        **kwargs,
) -> dict:
    """Dispatch to existing planners with a distributed framing."""
    k = str(kind).strip()
    if k not in KNOWN:
        raise ValueError(f"kind must be one of {KNOWN}")

    if k == "region_mosaic":
        inner = plan_region_raster_jobs(
            base_zoom=base_zoom,
            west=west, south=south, east=east, north=north,
            max_regions=max_regions,
            tile_deg=float(kwargs.get("tile_deg") or 0.25),
            max_windows_per_region=int(
                kwargs.get("max_windows_per_region") or 4096),
            band=int(kwargs.get("band") or 1),
            out_size=int(kwargs.get("out_size") or 64),
            resampling=str(kwargs.get("resampling") or "nearest"),
        )
    elif k == "terrain":
        inner = build_terrain_plan(
            west, south, east, north,
            kind=str(kwargs.get("terrain_kind") or "hillshade"),
            tile_deg=float(kwargs.get("tile_deg") or 0.25),
            max_windows=int(kwargs.get("max_windows") or 10_000),
            band=int(kwargs.get("band") or 1),
            out_size=int(kwargs.get("out_size") or 64),
        )
    elif k == "change_detect":
        inner = plan_change_detection(
            baseline_asset_id=str(kwargs.get("baseline_asset_id") or ""),
            compare_asset_id=str(kwargs.get("compare_asset_id") or ""),
            west=west, south=south, east=east, north=north,
            method=str(kwargs.get("method") or "abs_diff"),
            threshold=kwargs.get("threshold"),
            band=int(kwargs.get("band") or 1),
            tile_deg=float(kwargs.get("tile_deg") or 0.25),
            max_windows=int(kwargs.get("max_windows") or 10_000),
            out_size=int(kwargs.get("out_size") or 64),
        )
    elif k == "ndvi":
        inner = build_ndvi_plan(
            west, south, east, north,
            red_band=int(kwargs.get("red_band") or 1),
            nir_band=int(kwargs.get("nir_band") or 2),
            tile_deg=float(kwargs.get("tile_deg") or 0.25),
            max_windows=int(kwargs.get("max_windows") or 10_000),
            out_size=int(kwargs.get("out_size") or 64),
        )
        inner = {
            **inner,
            "vegetation_catalogue": inventory_vegetation_indices(
                include_research=False),
            "calibration_invented": False,
            "gdal_preferred": True,
        }
    elif k == "temporal_pairs":
        assets = kwargs.get("assets") or []
        inv = inventory_temporal_assets(assets)
        pairs = plan_temporal_pairs(
            inv, max_pairs=int(kwargs.get("max_pairs") or 64))
        inner = {
            "ok": bool(inv.get("ok")) and bool(pairs.get("ok")),
            "inventory": inv,
            "pairs": pairs,
            "times_invented": False,
            "gdal_preferred": True,
            "bounds": [west, south, east, north],
        }
    else:  # reproject
        inner = plan_reproject(
            asset_id=str(kwargs.get("asset_id") or ""),
            source_crs=str(kwargs.get("source_crs") or ""),
            target_crs=str(kwargs.get("target_crs") or ""),
            west=west, south=south, east=east, north=north,
            resampling=str(kwargs.get("resampling") or "bilinear"),
            tile_deg=float(kwargs.get("tile_deg") or 0.25),
            max_windows=int(kwargs.get("max_windows") or 10_000),
            out_size=int(kwargs.get("out_size") or 256),
        )

    return {
        "ok": bool(inner.get("ok")),
        "kind": k,
        "bounds": [west, south, east, north],
        "base_zoom": int(base_zoom) if k == "region_mosaic" else None,
        "inner": inner,
        "executed": False,
        "note": (
            "Distributed raster framing only — prefer GDAL for execution; "
            "does not invent elevation or load global rasters."
        ),
    }
