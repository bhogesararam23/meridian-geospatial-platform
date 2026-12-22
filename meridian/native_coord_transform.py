"""Native coordinate transform inventory / planning (research).

Documents Web Mercator / WGS84 helpers already on the engine surface.
Does not invent CRS transforms or adopt PROJ/C++ without evidence.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.native_surface import inventory_engine_surface


SUPPORTED_OPS = (
    "tile_xy",
    "tile_bounds_deg",
    "corridor_bbox",
    "densify_and_bbox",
)


def inventory_coord_transforms() -> dict:
    """Inventory coordinate-related ops from the native engine surface."""
    surface = inventory_engine_surface(include_research=False)
    available = []
    for g in surface.get("groups") or []:
        for op in g.get("ops") or []:
            if op in SUPPORTED_OPS:
                available.append({
                    "op": op,
                    "group": g.get("id"),
                    "production_path": bool(g.get("production_path")),
                })
    return {
        "ok": True,
        "ops": available,
        "op_count": len(available),
        "proj_adopted": False,
        "cxx_scaffold": False,
        "h3_replaced_xyz": False,
        "note": (
            "Coordinate transform inventory only — XYZ/WebMercator retained; "
            "do not replace with H3/S2 or adopt PROJ/C++ without measured "
            "evidence."
        ),
    }


def plan_coord_transform_batch(
        *,
        jobs: Sequence[Mapping],
) -> dict:
    """Plan batch tile_xy / tile_bounds jobs without executing them."""
    inv = inventory_coord_transforms()
    known = {o["op"] for o in inv["ops"]}
    planned = []
    skipped = []
    for raw in jobs:
        if not isinstance(raw, Mapping):
            skipped.append({"reason": "not_mapping"})
            continue
        op = str(raw.get("op") or "").strip()
        jid = str(raw.get("job_id") or raw.get("id") or "").strip() or None
        if op not in known:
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
            "z": raw.get("z"),
            "x": raw.get("x"),
            "y": raw.get("y"),
            "executed": False,
            "result": None,
        })
    return {
        "ok": True,
        "jobs": planned,
        "job_count": len(planned),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "executed": False,
        "results_invented": False,
        "proj_adopted": False,
        "note": inv["note"],
    }
