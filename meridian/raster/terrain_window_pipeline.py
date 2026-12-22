"""Multi-kind terrain derivative window pipeline (offline planning).

Schedules hillshade / slope / aspect window plans without inventing DEM
values or opening datasets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .terrain_plan import KNOWN_KINDS, build_terrain_plan


def plan_terrain_window_pipeline(
        *,
        west: float,
        south: float,
        east: float,
        north: float,
        kinds: Sequence[str] | None = None,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        band: int = 1,
        out_size: int = 64,
        inspect_doc: Mapping | None = None,
) -> dict:
    """Plan sequential terrain derivative kinds over one AOI."""
    wanted = [str(k).strip().lower() for k in (kinds or KNOWN_KINDS) if str(k).strip()]
    if not wanted:
        wanted = list(KNOWN_KINDS)
    plans = []
    total_jobs = 0
    for kind in wanted:
        if kind not in KNOWN_KINDS:
            plans.append({
                "kind": kind,
                "ok": False,
                "error": f"unknown kind; expected one of {KNOWN_KINDS}",
                "job_count": 0,
            })
            continue
        plan = build_terrain_plan(
            west, south, east, north,
            kind=kind,
            tile_deg=tile_deg,
            max_windows=max_windows,
            band=band,
            out_size=out_size,
            inspect_doc=inspect_doc,
        )
        plans.append(plan)
        total_jobs += int(plan.get("job_count") or 0)
    return {
        "ok": True,
        "kinds": wanted,
        "plans": plans,
        "total_job_count": total_jobs,
        "executed": False,
        "dem_values_invented": False,
        "note": (
            "Terrain window pipeline plan only — does not invent elevations "
            "or open DEM files; GDAL/Rasterio preferred for production mosaics."
        ),
    }
