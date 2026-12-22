"""Distribute raster window jobs across XYZ geographic regions.

Combines ``geo_compute.plan_xyz_regions`` with ``mosaic_plan.build_mosaic_plan``
so a large AOI is split into independently processable region shards —
peak RAM tracks one region, not the full mosaic.
"""
from __future__ import annotations

from collections.abc import Mapping

from meridian.geo_compute import plan_xyz_regions
from meridian.raster.mosaic_plan import build_mosaic_plan


def plan_region_raster_jobs(
        *,
        base_zoom: int,
        west: float,
        south: float,
        east: float,
        north: float,
        max_regions: int = 1024,
        tile_deg: float = 0.25,
        max_windows_per_region: int = 4096,
        band: int = 1,
        out_size: int = 64,
        resampling: str = "nearest",
) -> dict:
    """Emit per-region mosaic window plans for a lon/lat AOI."""
    regions = plan_xyz_regions(
        base_zoom=base_zoom,
        west=west, south=south, east=east, north=north,
        max_regions=max_regions,
    )
    shards = []
    total_windows = 0
    truncated_windows = False
    for r in regions.get("regions") or []:
        bbox = r.get("bbox") or []
        if len(bbox) != 4:
            continue
        rw, rs, re, rn = (float(x) for x in bbox)
        # Clip region tile to the query AOI so edge regions stay tight.
        cw = max(rw, west)
        cs = max(rs, south)
        ce = min(re, east)
        cn = min(rn, north)
        if cw >= ce or cs >= cn:
            continue
        mosaic = build_mosaic_plan(
            cw, cs, ce, cn,
            tile_deg=tile_deg,
            max_windows=max_windows_per_region,
            band=band,
            out_size=out_size,
            resampling=resampling,
        )
        if mosaic.get("plan", {}).get("truncated"):
            truncated_windows = True
        n = int(mosaic.get("job_count") or 0)
        total_windows += n
        shards.append({
            "region_id": r["region_id"],
            "bbox": [cw, cs, ce, cn],
            "window_count": n,
            "jobs": mosaic.get("jobs") or [],
            "mosaic_ok": bool(mosaic.get("ok")),
        })
    return {
        "ok": True,
        "base_zoom": base_zoom,
        "bbox": [west, south, east, north],
        "region_count": len(shards),
        "regions_truncated": bool(regions.get("truncated")),
        "windows_truncated": truncated_windows,
        "total_windows": total_windows,
        "shards": shards,
        "note": (
            "Distributed raster plan only — execute one shard at a time; "
            "does not open COGs or invent elevation values."
        ),
    }


def summarize_region_raster_plan(plan: Mapping) -> dict:
    """Compact rollup for logging / CLI."""
    shards = plan.get("shards") or []
    counts = [int(s.get("window_count") or 0) for s in shards
              if isinstance(s, Mapping)]
    return {
        "ok": bool(plan.get("ok")),
        "region_count": len(counts),
        "total_windows": sum(counts),
        "max_windows_in_region": max(counts) if counts else 0,
        "min_windows_in_region": min(counts) if counts else 0,
        "regions_truncated": bool(plan.get("regions_truncated")),
        "windows_truncated": bool(plan.get("windows_truncated")),
        "note": "Summary only — not pixel evidence",
    }
