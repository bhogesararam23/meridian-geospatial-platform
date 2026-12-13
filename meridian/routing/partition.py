"""Geographic graph partitioning helpers (research; no fake global coverage).

Splits nodes by lon/lat midlines into quadrant (or custom) cells and
reports border edges. Does not invent directionality or write packages.
"""
from __future__ import annotations

from typing import Mapping, Sequence


def node_quadrant(lon: float, lat: float, mid_lon: float, mid_lat: float) -> int:
    """Return quadrant id 0..3: SW=0, SE=1, NW=2, NE=3."""
    east = lon >= mid_lon
    north = lat >= mid_lat
    if not north and not east:
        return 0
    if not north and east:
        return 1
    if north and not east:
        return 2
    return 3


def partition_report(
        nodes: Sequence[Mapping],
        edges: Sequence[Mapping],
        *,
        mid_lon: float | None = None,
        mid_lat: float | None = None,
) -> dict:
    """Partition nodes by lon/lat midlines; count border edges.

    ``nodes`` entries need ``node_id`` (or ``id``) and ``lon``/``lat``
    (or ``x``/``y``). ``edges`` need ``from_node``/``to_node``.
    """
    coords: dict = {}
    lons: list[float] = []
    lats: list[float] = []
    for n in nodes:
        if not isinstance(n, Mapping):
            continue
        nid = n.get("node_id", n.get("id"))
        lon = n.get("lon", n.get("x"))
        lat = n.get("lat", n.get("y"))
        if nid is None or lon is None or lat is None:
            continue
        try:
            lon_f, lat_f = float(lon), float(lat)
        except (TypeError, ValueError):
            continue
        coords[nid] = (lon_f, lat_f)
        lons.append(lon_f)
        lats.append(lat_f)
    if not coords:
        return {"ok": False, "error": "no nodes with coordinates"}
    if mid_lon is None:
        mid_lon = (min(lons) + max(lons)) / 2.0
    if mid_lat is None:
        mid_lat = (min(lats) + max(lats)) / 2.0
    part: dict = {nid: node_quadrant(lon, lat, mid_lon, mid_lat)
                  for nid, (lon, lat) in coords.items()}
    counts = [0, 0, 0, 0]
    for q in part.values():
        counts[q] += 1
    border = 0
    internal = 0
    skipped = 0
    for e in edges:
        if not isinstance(e, Mapping):
            skipped += 1
            continue
        a, b = e.get("from_node"), e.get("to_node")
        if a not in part or b not in part:
            skipped += 1
            continue
        if part[a] == part[b]:
            internal += 1
        else:
            border += 1
    return {
        "ok": True,
        "mid_lon": mid_lon,
        "mid_lat": mid_lat,
        "node_count": len(part),
        "quadrant_node_counts": counts,
        "edges_internal": internal,
        "edges_border": border,
        "edges_skipped": skipped,
        "border_fraction": (
            border / (border + internal) if (border + internal) else 0.0
        ),
        "note": "research helper; no package write; no invented directionality",
    }
