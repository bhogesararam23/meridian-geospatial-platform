"""Vegetation index catalogue for raster compute (planning only).

Documents NDVI and related indices without inventing reflectance
calibration or claiming production GDAL pipelines are replaced.
"""
from __future__ import annotations

from typing import Mapping, Sequence


INDICES = (
    {
        "id": "ndvi",
        "formula": "(NIR - Red) / (NIR + Red)",
        "bands": ("red", "nir"),
        "production_default": True,
        "planner": "meridian.raster.ndvi_plan.build_ndvi_plan",
        "note": "Prefer GDAL/Rasterio for production COG windows",
    },
    {
        "id": "evi",
        "formula": "2.5 * (NIR - Red) / (NIR + 6*Red - 7.5*Blue + 1)",
        "bands": ("blue", "red", "nir"),
        "production_default": False,
        "planner": None,
        "note": "Research — no Meridian planner yet; do not invent constants",
    },
    {
        "id": "ndwi",
        "formula": "(Green - NIR) / (Green + NIR)",
        "bands": ("green", "nir"),
        "production_default": False,
        "planner": None,
        "note": "Research — water index; planner not landed",
    },
)


def inventory_vegetation_indices(
        *,
        include_research: bool = True,
) -> dict:
    rows = []
    for item in INDICES:
        if not include_research and not item.get("production_default"):
            continue
        rows.append(dict(item))
    return {
        "ok": True,
        "index_count": len(rows),
        "indices": rows,
        "calibration_invented": False,
        "gdal_preferred": True,
        "note": (
            "Vegetation index catalogue only — does not open rasters or "
            "invent reflectance scale/offset; prefer GDAL for production."
        ),
    }


def gate_index_enablement(
        index_id: str,
        *,
        evidence_refs: Sequence[str] | None = None,
        planner_present: bool | None = None,
) -> dict:
    """Refuse production claims without planner + evidence refs."""
    match = next((i for i in INDICES if i["id"] == index_id), None)
    if match is None:
        return {
            "ok": False,
            "index_id": index_id,
            "allowed": False,
            "reason": "unknown_index",
        }
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    has_planner = (
        bool(match.get("planner"))
        if planner_present is None
        else bool(planner_present)
    )
    allowed = bool(has_planner and refs and match.get("production_default"))
    return {
        "ok": True,
        "index_id": index_id,
        "allowed": allowed,
        "production_ready": False,
        "has_planner": has_planner,
        "evidence_refs": refs,
        "calibration_invented": False,
        "reason": (
            None if allowed else
            "need planner + evidence_refs + production_default index"
        ),
        "note": (
            "Even when allowed, production_ready stays false — owner review "
            "required before operational publication."
        ),
    }
