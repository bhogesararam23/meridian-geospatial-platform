"""Windowed raster statistics job plans (research — no pixel I/O).

Builds sequential stats jobs over COG windows. Prefer GDAL/Rasterio for
production COG workflows; this planner only schedules kwargs.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from .mosaic_plan import attach_path, build_mosaic_plan

DEFAULT_METRICS = ("min", "max", "mean", "count")


def build_stats_plan(
        west: float,
        south: float,
        east: float,
        north: float,
        *,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
        bands: Sequence[int] = (1,),
        metrics: Sequence[str] = DEFAULT_METRICS,
        out_size: int = 64,
        resampling: str = "nearest",
        inspect_doc: Mapping[str, Any] | None = None,
        require_metadata_qc: bool = False,
) -> dict:
    """Plan windowed stats reads for one or more bands.

    Does not open datasets or invent nodata/scale/offset. Each job is
    suitable for ``cog.window_stats`` once ``path`` is attached.

    Optional ``inspect_doc`` (from ``cog.inspect``) runs header metadata
    QC; when ``require_metadata_qc`` is True, failing QC rejects the plan.
    """
    metadata_qc = None
    if inspect_doc is not None:
        from . import metadata_qc as mq
        metadata_qc = mq.validate_inspect_doc(inspect_doc)
        if require_metadata_qc and not metadata_qc.get("ok"):
            return {
                "ok": False,
                "error": "metadata_qc_failed",
                "metadata_qc": metadata_qc,
                "jobs": [],
                "job_count": 0,
            }
    band_list = [int(b) for b in bands]
    if not band_list:
        return {
            "ok": False,
            "error": "bands required",
            "jobs": [],
            "job_count": 0,
            "metadata_qc": metadata_qc,
        }
    metric_list = [str(m) for m in metrics if str(m).strip()]
    if not metric_list:
        metric_list = list(DEFAULT_METRICS)

    base = build_mosaic_plan(
        west, south, east, north,
        tile_deg=tile_deg,
        max_windows=max_windows,
        band=band_list[0],
        out_size=out_size,
        resampling=resampling,
    )
    if not base.get("ok"):
        return {
            "ok": False,
            "error": base.get("error"),
            "jobs": [],
            "job_count": 0,
            "mosaic": base,
            "metadata_qc": metadata_qc,
        }

    jobs = []
    for band in band_list:
        for j in base.get("jobs") or []:
            if not isinstance(j, Mapping):
                continue
            jobs.append({
                **dict(j),
                "band": band,
                "metrics": list(metric_list),
                "kind": "window_stats",
            })

    return {
        "ok": True,
        "job_count": len(jobs),
        "jobs": jobs,
        "bands": band_list,
        "metrics": metric_list,
        "tile_deg": float(tile_deg),
        "bounds": base.get("bounds"),
        "window_count": base.get("job_count"),
        "metadata_qc": metadata_qc,
        "note": (
            "Sequential windowed stats plan only — execute via "
            "cog.window_stats; prefer GDAL for production COG mosaics/"
            "statistics. Does not invent scale/offset/nodata."
        ),
    }


def stamp_paths(plan: Mapping[str, Any], path: str) -> dict:
    """Attach a COG path to every stats job."""
    return attach_path(plan, path)


def summarize_plan(plan: Mapping[str, Any]) -> dict:
    """Compact summary for logs / benches."""
    if not isinstance(plan, Mapping):
        return {"ok": False, "error": "invalid plan"}
    return {
        "ok": bool(plan.get("ok")),
        "job_count": plan.get("job_count"),
        "window_count": plan.get("window_count"),
        "bands": plan.get("bands"),
        "metrics": plan.get("metrics"),
        "bounds": plan.get("bounds"),
        "note": plan.get("note"),
    }
