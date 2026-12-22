"""Raster / COG metadata QC without inventing scale, offset, or nodata.

Operates on dicts produced by ``cog.inspect`` / ``band_scale_offset``.
Does not open datasets in this module.
"""
from __future__ import annotations

import math
from typing import Any
from collections.abc import Mapping, Sequence


def validate_band_scale_offset(bands: Sequence[Mapping[str, Any]]) -> dict:
    """Check scale/offset/nodata records for finiteness and sanity."""
    issues = []
    rows = []
    for i, b in enumerate(bands or []):
        if not isinstance(b, Mapping):
            issues.append({"index": i, "error": "band_not_mapping"})
            continue
        band = b.get("band", i + 1)
        try:
            scale = float(b.get("scale", 1.0))
        except (TypeError, ValueError):
            scale = float("nan")
            issues.append({"band": band, "error": "scale_not_numeric"})
        try:
            offset = float(b.get("offset", 0.0))
        except (TypeError, ValueError):
            offset = float("nan")
            issues.append({"band": band, "error": "offset_not_numeric"})
        if not math.isfinite(scale):
            issues.append({"band": band, "error": "scale_not_finite"})
        if not math.isfinite(offset):
            issues.append({"band": band, "error": "offset_not_finite"})
        if scale == 0.0:
            issues.append({"band": band, "error": "scale_zero"})
        nd = b.get("nodata")
        nd_ok = True
        if nd is not None:
            try:
                nd_f = float(nd)
                nd_ok = math.isfinite(nd_f) or math.isnan(nd_f)
            except (TypeError, ValueError):
                nd_ok = False
                issues.append({"band": band, "error": "nodata_not_numeric"})
        rows.append({
            "band": band,
            "scale": scale if math.isfinite(scale) else None,
            "offset": offset if math.isfinite(offset) else None,
            "nodata": nd,
            "nodata_ok": nd_ok,
        })
    return {
        "ok": len(issues) == 0,
        "band_count": len(rows),
        "bands": rows,
        "issues": issues,
        "issue_count": len(issues),
        "note": (
            "Header QC only — does not invent physical units or replace "
            "GDAL/Rasterio COG validation."
        ),
    }


def validate_inspect_doc(doc: Mapping[str, Any] | None) -> dict:
    """Validate a ``cog.inspect``-shaped document."""
    if not isinstance(doc, Mapping):
        return {
            "ok": False,
            "error": "inspect_doc_required",
            "note": "Pass cog.inspect output; this helper does not open files.",
        }
    issues = []
    width = doc.get("width")
    height = doc.get("height")
    w: int | None
    h: int | None
    try:
        if width is None or height is None:
            raise TypeError("dimensions missing")
        w = int(width)
        h = int(height)
        if w <= 0 or h <= 0:
            issues.append({"error": "non_positive_dimensions"})
    except (TypeError, ValueError):
        issues.append({"error": "dimensions_not_int"})
        w = h = None
    crs = doc.get("crs")
    if crs in (None, "", "null"):
        issues.append({"error": "crs_missing"})
    bands = doc.get("bands") or doc.get("band_scale_offset") or []
    band_qc = validate_band_scale_offset(bands if isinstance(bands, list) else [])
    if not band_qc.get("ok"):
        issues.extend(band_qc.get("issues") or [])
    return {
        "ok": len(issues) == 0 and bool(band_qc.get("ok")),
        "width": w,
        "height": h,
        "crs": crs,
        "nodata": doc.get("nodata"),
        "band_qc": band_qc,
        "issues": issues,
        "issue_count": len(issues),
        "note": (
            "Metadata QC only — prefer GDAL for production COG workflows; "
            "does not invent elevation units."
        ),
    }
