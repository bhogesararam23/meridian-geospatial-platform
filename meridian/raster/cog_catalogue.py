"""COG catalogue inventory for elevation / imagery assets (offline).

Records caller-supplied COG cards without inventing CRS, licences, or
pixel values. Prefers GDAL/Rasterio for production reads.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def inventory_cog_catalogue(
        assets: Sequence[Mapping],
) -> dict:
    """Summarize COG asset cards for a raster catalogue."""
    rows = []
    skipped = []
    for raw in assets:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        aid = str(raw.get("asset_id") or raw.get("id") or "").strip()
        if not aid:
            skipped.append({"reason": "missing_asset_id"})
            continue
        path = raw.get("path") or raw.get("uri")
        if not path:
            skipped.append({"asset_id": aid, "reason": "missing_path"})
            continue
        rows.append({
            "asset_id": aid,
            "path": path,
            "crs": raw.get("crs"),
            "bbox": raw.get("bbox"),
            "bands": raw.get("bands"),
            "dtype": raw.get("dtype"),
            "licence_class": raw.get("licence_class"),
            "kind": raw.get("kind") or "imagery",
            "has_overviews": bool(raw.get("has_overviews")),
            "windowed_ready": bool(raw.get("windowed_ready") or path),
        })
    elevation = sum(1 for r in rows if str(r.get("kind") or "") in ("elevation", "dem", "dtm", "dsm"))
    return {
        "ok": True,
        "assets": rows,
        "asset_count": len(rows),
        "elevation_count": elevation,
        "skipped": skipped,
        "skipped_count": len(skipped),
        "pixels_invented": False,
        "licences_invented": False,
        "prefer_gdal": True,
        "note": (
            "COG catalogue inventory only — does not invent CRS/licences/"
            "pixels; prefer GDAL/Rasterio for production windowed reads."
        ),
    }
