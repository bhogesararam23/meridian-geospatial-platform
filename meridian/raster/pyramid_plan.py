"""Multi-resolution raster pyramid planning (research).

Plans overview levels for a COG-backed DEM/imagery asset without
building pyramids or inventing pixel values. Prefer GDAL overviews for
production.
"""
from __future__ import annotations

from collections.abc import Sequence


def plan_pyramid_levels(
        *,
        asset_id: str,
        width: int,
        height: int,
        min_size: int = 256,
        factor: int = 2,
        max_levels: int = 12,
) -> dict:
    """Emit overview level sizes until both dims fall below ``min_size``."""
    if not str(asset_id).strip():
        raise ValueError("asset_id required")
    if width < 1 or height < 1:
        raise ValueError("width and height must be >= 1")
    if min_size < 1:
        raise ValueError("min_size must be >= 1")
    if factor < 2:
        raise ValueError("factor must be >= 2")
    if max_levels < 1:
        raise ValueError("max_levels must be >= 1")

    levels = [{
        "level": 0,
        "width": int(width),
        "height": int(height),
        "scale": 1,
        "kind": "full_resolution",
    }]
    w, h, scale = int(width), int(height), 1
    truncated = False
    while len(levels) < max_levels:
        if w <= min_size and h <= min_size:
            break
        nw = max(1, w // factor)
        nh = max(1, h // factor)
        if nw == w and nh == h:
            break
        scale *= factor
        w, h = nw, nh
        levels.append({
            "level": len(levels),
            "width": w,
            "height": h,
            "scale": scale,
            "kind": "overview",
        })
    else:
        # Hit max_levels while still larger than min_size.
        truncated = not (w <= min_size and h <= min_size)

    return {
        "ok": True,
        "asset_id": str(asset_id),
        "level_count": len(levels),
        "levels": levels,
        "min_size": int(min_size),
        "factor": int(factor),
        "truncated": truncated,
        "built": False,
        "note": (
            "Pyramid size plan only — does not write overviews; prefer "
            "GDAL gdaladdo / COG internal overviews for production."
        ),
    }


def plan_pyramid_jobs(
        *,
        asset_id: str,
        width: int,
        height: int,
        resampling: str = "average",
        levels: Sequence[int] | None = None,
        min_size: int = 256,
) -> dict:
    """Turn selected pyramid levels into sequential build job stubs."""
    base = plan_pyramid_levels(
        asset_id=asset_id, width=width, height=height, min_size=min_size)
    want = set(int(x) for x in levels) if levels is not None else None
    jobs = []
    for lvl in base["levels"]:
        if lvl["level"] == 0:
            continue
        if want is not None and lvl["level"] not in want:
            continue
        jobs.append({
            "job_id": f"pyr-{asset_id}-L{lvl['level']}",
            "asset_id": str(asset_id),
            "level": lvl["level"],
            "width": lvl["width"],
            "height": lvl["height"],
            "scale": lvl["scale"],
            "resampling": str(resampling),
            "kind": "pyramid_overview",
        })
    return {
        "ok": True,
        "asset_id": str(asset_id),
        "job_count": len(jobs),
        "jobs": jobs,
        "resampling": str(resampling),
        "built": False,
        "note": base["note"],
    }
