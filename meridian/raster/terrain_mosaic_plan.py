"""Terrain mosaic planning over elevation COG catalogues (offline).

Composes COG catalogue inventory with mosaic window plans without
inventing DEM values.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .cog_catalogue import inventory_cog_catalogue
from .mosaic_plan import build_mosaic_plan


def plan_terrain_mosaic(
        *,
        assets: Sequence[Mapping],
        west: float,
        south: float,
        east: float,
        north: float,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
) -> dict:
    """Plan a terrain mosaic AOI over catalogue elevation assets."""
    catalogue = inventory_cog_catalogue(assets)
    elevation = [
        a for a in (catalogue.get("assets") or [])
        if str(a.get("kind") or "") in ("elevation", "dem", "dtm", "dsm")
    ]
    mosaic = build_mosaic_plan(
        west, south, east, north,
        tile_deg=tile_deg,
        max_windows=max_windows,
    )
    return {
        "ok": True,
        "catalogue": catalogue,
        "elevation_asset_count": len(elevation),
        "elevation_assets": elevation,
        "mosaic": mosaic,
        "executed": False,
        "elevations_invented": False,
        "prefer_gdal": True,
        "note": (
            "Terrain mosaic plan only — does not invent DEM values; prefer "
            "GDAL/Rasterio for production COG mosaics."
        ),
    }
