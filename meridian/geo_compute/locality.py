"""Geographic locality / worker affinity planning (no message bus).

Assigns region jobs to workers that declare home regions or bboxes so
work stays near data replicas. File-record planning only — no Kafka/
NATS/gRPC and no automatic data movement.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .region_plan import lonlat_to_tile, tile_bounds_deg


def _region_center(region_id: str) -> tuple[float, float] | None:
    parts = str(region_id).split("/")
    if len(parts) != 3:
        return None
    try:
        z, x, y = int(parts[0]), int(parts[1]), int(parts[2])
        w, s, e, n = tile_bounds_deg(z, x, y)
    except (TypeError, ValueError):
        return None
    return ((w + e) / 2.0, (s + n) / 2.0)


def _bbox_contains(bbox: Sequence[float], lon: float, lat: float) -> bool:
    west, south, east, north = (float(x) for x in bbox)
    return west <= lon <= east and south <= lat <= north


def plan_locality_assignments(
        *,
        region_ids: Sequence[str],
        workers: Sequence[Mapping],
        prefer_declared_regions: bool = True,
) -> dict:
    """Assign each region to at most one preferred live worker.

    Worker fields:
      - ``worker_id`` (required)
      - ``home_regions`` optional list of region_id strings
      - ``home_bbox`` optional ``[west,south,east,north]``
      - ``live`` optional bool (default True)

    Unmatched regions are listed under ``unassigned`` for the caller to
    place with round-robin or remote replicas — this planner never
    invents workers.
    """
    live_workers: list[dict[str, Any]] = []
    for w in workers:
        if not isinstance(w, Mapping):
            continue
        wid = str(w.get("worker_id") or "").strip()
        if not wid:
            continue
        if w.get("live") is False:
            continue
        homes = [str(r) for r in (w.get("home_regions") or []) if str(r)]
        bbox = w.get("home_bbox")
        if bbox is not None and len(bbox) != 4:
            bbox = None
        live_workers.append({
            "worker_id": wid,
            "home_regions": homes,
            "home_bbox": list(bbox) if bbox is not None else None,
            "load": 0,
        })

    assignments: list[dict[str, Any]] = []
    unassigned = []
    for rid in region_ids:
        rid_s = str(rid).strip()
        if not rid_s:
            continue
        center = _region_center(rid_s)
        scored: list[tuple[int, int, str, dict[str, Any]]] = []
        for w in live_workers:
            score = 0
            if prefer_declared_regions and rid_s in w["home_regions"]:
                score += 100
            if w["home_bbox"] is not None and center is not None:
                if _bbox_contains(w["home_bbox"], center[0], center[1]):
                    score += 50
            if score > 0:
                scored.append((score, -w["load"], w["worker_id"], w))
        if not scored:
            unassigned.append(rid_s)
            continue
        scored.sort(reverse=True)
        _, _, wid, wref = scored[0]
        wref["load"] += 1
        assignments.append({
            "region_id": rid_s,
            "worker_id": wid,
            "affinity_score": scored[0][0],
        })

    by_worker: dict[str, list[str]] = {}
    for a in assignments:
        by_worker.setdefault(a["worker_id"], []).append(a["region_id"])

    return {
        "ok": True,
        "assignment_count": len(assignments),
        "unassigned_count": len(unassigned),
        "assignments": assignments,
        "unassigned": unassigned,
        "by_worker": {k: list(v) for k, v in by_worker.items()},
        "worker_count": len(live_workers),
        "note": (
            "Locality affinity plan only — does not move artifacts or "
            "start workers; unassigned regions need explicit fallback."
        ),
    }


def worker_home_from_point(
        *,
        worker_id: str,
        lon: float,
        lat: float,
        base_zoom: int,
        pad_tiles: int = 1,
) -> dict:
    """Derive a home region set around a worker's declared location."""
    if pad_tiles < 0:
        raise ValueError("pad_tiles must be >= 0")
    z, x, y = lonlat_to_tile(lon, lat, base_zoom)
    n = 2 ** base_zoom
    regions = []
    for dx in range(-pad_tiles, pad_tiles + 1):
        for dy in range(-pad_tiles, pad_tiles + 1):
            xx, yy = x + dx, y + dy
            if 0 <= xx < n and 0 <= yy < n:
                regions.append(f"{base_zoom}/{xx}/{yy}")
    w, s, e, nlat = tile_bounds_deg(z, x, y)
    # Expand bbox by pad in tile degrees approximately via neighbour tiles.
    if regions:
        bounds = [tile_bounds_deg(
            *[int(p) for p in r.split("/")]) for r in regions]
        west = min(b[0] for b in bounds)
        south = min(b[1] for b in bounds)
        east = max(b[2] for b in bounds)
        north = max(b[3] for b in bounds)
        home_bbox = [west, south, east, north]
    else:
        home_bbox = [w, s, e, nlat]
    return {
        "ok": True,
        "worker_id": str(worker_id),
        "base_zoom": int(base_zoom),
        "home_regions": sorted(regions),
        "home_bbox": home_bbox,
        "note": (
            "Derived home footprint from caller-supplied lon/lat — does "
            "not register the worker."
        ),
    }
