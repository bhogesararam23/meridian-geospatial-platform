"""Native spatial filter batch planning (offline).

Plans filter_radius / filter_aabb / filter_boxes jobs against the engine
surface without inventing hit sets or adopting SIMD/C++.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.native_surface import inventory_engine_surface


FILTER_OPS = ("filter_radius", "filter_aabb", "filter_boxes", "doc_overlaps")


def plan_spatial_filters(
        *,
        jobs: Sequence[Mapping],
) -> dict:
    """Plan native spatial filter ops for caller-supplied queries."""
    surface = inventory_engine_surface(include_research=False)
    available = set()
    for g in surface.get("groups") or []:
        if g.get("id") == "filters":
            available = set(g.get("ops") or [])
            break
    planned = []
    skipped = []
    for raw in jobs:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        op = str(raw.get("op") or "").strip()
        jid = str(raw.get("job_id") or raw.get("id") or "").strip() or None
        if op not in FILTER_OPS or op not in available:
            skipped.append({
                "job_id": jid,
                "op": op or None,
                "reason": "unsupported_op",
            })
            continue
        planned.append({
            "job_id": jid,
            "op": op,
            "lon": raw.get("lon"),
            "lat": raw.get("lat"),
            "radius_m": raw.get("radius_m"),
            "bbox": raw.get("bbox"),
            "executed": False,
            "hits": None,
        })
    return {
        "ok": True,
        "jobs": planned,
        "job_count": len(planned),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "available_ops": sorted(available & set(FILTER_OPS)),
        "executed": False,
        "hits_invented": False,
        "simd_adopted": False,
        "cxx_scaffold": False,
        "note": (
            "Spatial filter plan only — does not invoke meridian-geo or "
            "invent hits; pair with native_batch_plan for execution."
        ),
    }
