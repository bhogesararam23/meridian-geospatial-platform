"""Bind geo_compute locality homes onto worker registry meta.

Helpers only — does not start workers or move artifacts.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.geo_compute.locality import (
    plan_locality_assignments,
    worker_home_from_point,
)


def meta_with_home(
        meta: Mapping | None,
        *,
        home_regions: Sequence[str] | None = None,
        home_bbox: Sequence[float] | None = None,
) -> dict:
    """Merge locality home fields into a worker meta dict."""
    out = dict(meta or {})
    if home_regions is not None:
        out["home_regions"] = [str(r) for r in home_regions if str(r)]
    if home_bbox is not None:
        if len(home_bbox) != 4:
            raise ValueError("home_bbox must be west,south,east,north")
        out["home_bbox"] = [float(x) for x in home_bbox]
    return out


def register_payload_from_point(
        *,
        worker_id: str,
        lon: float,
        lat: float,
        base_zoom: int,
        pad_tiles: int = 1,
        capabilities: Sequence[str] | None = None,
        meta: Mapping | None = None,
) -> dict:
    """Build WorkerRegistry.register kwargs with derived home footprint."""
    home = worker_home_from_point(
        worker_id=worker_id, lon=lon, lat=lat,
        base_zoom=base_zoom, pad_tiles=pad_tiles)
    return {
        "worker_id": str(worker_id),
        "capabilities": list(capabilities or []),
        "meta": meta_with_home(
            meta,
            home_regions=home["home_regions"],
            home_bbox=home["home_bbox"],
        ),
        "home": home,
        "note": (
            "Registration payload only — caller must invoke "
            "WorkerRegistry.register; does not contact a bus."
        ),
    }


def assign_regions_from_registry(
        *,
        region_ids: Sequence[str],
        workers: Sequence[Mapping],
) -> dict:
    """Plan locality assignments from registry-shaped worker docs.

    Accepts list_workers live rows or register payloads; reads
    ``home_regions`` / ``home_bbox`` from top-level or ``meta``.
    """
    normalized = []
    for w in workers:
        if not isinstance(w, Mapping):
            continue
        wid = str(w.get("worker_id") or "").strip()
        if not wid:
            continue
        raw_meta = w.get("meta")
        meta = raw_meta if isinstance(raw_meta, Mapping) else {}
        homes = w.get("home_regions") or meta.get("home_regions") or []
        bbox = w.get("home_bbox") or meta.get("home_bbox")
        normalized.append({
            "worker_id": wid,
            "home_regions": list(homes),
            "home_bbox": bbox,
            "live": w.get("live", True),
        })
    return plan_locality_assignments(
        region_ids=region_ids, workers=normalized)
