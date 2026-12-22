"""Batch geometry validation planning against the native engine surface.

Plans validate_ring / filter ops without inventing geometry results or
adopting SIMD/C++.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.native_surface import inventory_engine_surface


def plan_geometry_validation(
        *,
        geometries: Sequence[Mapping],
        require_closed: bool = True,
) -> dict:
    """Plan native ring validation jobs for caller-supplied geometries.

    Each geometry needs ``geom_id`` and optional ``ring`` / ``coords``.
    Does not execute meridian-geo or invent validity.
    """
    surface = inventory_engine_surface(include_research=False)
    ring_ops = []
    for g in surface.get("groups") or []:
        if g.get("id") == "ring":
            ring_ops = list(g.get("ops") or [])
            break
    has_validate = "validate_ring" in ring_ops

    jobs = []
    skipped = []
    for raw in geometries:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        gid = str(raw.get("geom_id") or raw.get("id") or "").strip()
        if not gid:
            skipped.append({"reason": "missing_geom_id"})
            continue
        coords = raw.get("ring") or raw.get("coords") or raw.get("coordinates")
        if not isinstance(coords, Sequence) or isinstance(coords, (str, bytes)):
            skipped.append({"geom_id": gid, "reason": "missing_coords"})
            continue
        n = len(coords)
        jobs.append({
            "geom_id": gid,
            "op": "validate_ring" if has_validate else None,
            "require_closed": bool(require_closed),
            "coord_count": n,
            "executed": False,
            "valid": None,
        })
    return {
        "ok": True,
        "jobs": jobs,
        "job_count": len(jobs),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "validate_ring_available": has_validate,
        "executed": False,
        "simd_adopted": False,
        "cxx_scaffold": False,
        "validity_invented": False,
        "note": (
            "Geometry validation plan only — does not invoke meridian-geo "
            "or invent validity; pair with native_batch_plan for execution "
            "scheduling."
        ),
    }
