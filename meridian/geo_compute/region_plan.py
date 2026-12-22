"""Partition geographic work into XYZ coverage cells for regional compute.

Uses the same XYZ cell convention as the coverage index — does **not**
replace cells with H3/S2. Regions are independently processable so a
global dataset need not fit in one process's memory.

Research / planning only: does not launch workers or invent coverage.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence


def _clamp_lat(lat: float) -> float:
    return max(-85.05112878, min(85.05112878, float(lat)))


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int, int]:
    """Slippy-map tile containing ``(lon, lat)`` at zoom ``z``."""
    if z < 0 or z > 22:
        raise ValueError("z must be in 0..22")
    n = 2 ** z
    lat = _clamp_lat(lat)
    x = int((float(lon) + 180.0) / 360.0 * n)
    s = math.sin(lat * math.pi / 180.0)
    y = int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n)
    x = max(0, min(n - 1, x))
    y = max(0, min(n - 1, y))
    return z, x, y


def tile_bounds_deg(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return ``(west, south, east, north)`` for XYZ tile."""
    n = 2 ** z
    if x < 0 or y < 0 or x >= n or y >= n:
        raise ValueError("tile out of range")
    west = x / n * 360.0 - 180.0
    east = (x + 1) / n * 360.0 - 180.0

    def _lat(ty: float) -> float:
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * ty / n))))

    north = min(_lat(y), 85.05112878)
    south = max(_lat(y + 1), -85.05112878)
    return west, south, east, north


def plan_xyz_regions(
        *,
        base_zoom: int,
        west: float = -180.0,
        south: float = -85.05112878,
        east: float = 180.0,
        north: float = 85.05112878,
        max_regions: int = 65_536,
) -> dict:
    """Enumerate XYZ cells covering a lon/lat bbox at ``base_zoom``.

    Caps at ``max_regions`` — callers must raise zoom or shrink the bbox
    rather than materializing a planet-scale list in one process.
    """
    if base_zoom < 0 or base_zoom > 16:
        raise ValueError("base_zoom must be in 0..16 for planning safety")
    if west >= east or south >= north:
        raise ValueError("bbox must have west<east and south<north")
    if max_regions < 1:
        raise ValueError("max_regions must be >= 1")

    _, x0, y_north = lonlat_to_tile(west, north, base_zoom)
    _, x1, y_south = lonlat_to_tile(east, south, base_zoom)
    # At fixed z, y increases southward.
    y0, y1 = min(y_north, y_south), max(y_north, y_south)
    x0, x1 = min(x0, x1), max(x0, x1)
    n_x = x1 - x0 + 1
    n_y = y1 - y0 + 1
    total = n_x * n_y
    truncated = total > max_regions
    regions = []
    count = 0
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            if count >= max_regions:
                break
            b = tile_bounds_deg(base_zoom, x, y)
            regions.append({
                "region_id": f"{base_zoom}/{x}/{y}",
                "z": base_zoom,
                "x": x,
                "y": y,
                "bbox": list(b),
            })
            count += 1
        if count >= max_regions:
            break
    return {
        "ok": True,
        "base_zoom": base_zoom,
        "bbox": [west, south, east, north],
        "region_count": len(regions),
        "enumerated_capacity": total,
        "truncated": truncated,
        "regions": regions,
        "note": (
            "XYZ regional plan for independent compute — does not replace "
            "coverage cells with H3/S2; does not load global data into RAM."
        ),
    }


def assign_points_to_regions(
        points: Sequence[Mapping],
        *,
        base_zoom: int,
) -> dict:
    """Bucket ``{lon,lat}`` / ``{x,y}`` points into XYZ region ids.

    Unknown / non-finite coordinates are skipped (reported, not invented).
    """
    if base_zoom < 0 or base_zoom > 22:
        raise ValueError("base_zoom must be in 0..22")
    buckets: dict[str, list[int]] = {}
    skipped = 0
    for i, p in enumerate(points):
        if not isinstance(p, Mapping):
            skipped += 1
            continue
        lon = p.get("lon", p.get("x"))
        lat = p.get("lat", p.get("y"))
        try:
            lon_f, lat_f = float(lon), float(lat)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if not (math.isfinite(lon_f) and math.isfinite(lat_f)):
            skipped += 1
            continue
        if abs(lon_f) > 180.0 or abs(lat_f) > 90.0:
            skipped += 1
            continue
        z, x, y = lonlat_to_tile(lon_f, lat_f, base_zoom)
        rid = f"{z}/{x}/{y}"
        buckets.setdefault(rid, []).append(i)
    return {
        "ok": True,
        "base_zoom": base_zoom,
        "point_count": len(points),
        "assigned_count": sum(len(v) for v in buckets.values()),
        "skipped": skipped,
        "region_count": len(buckets),
        "assignments": {
            k: v for k, v in sorted(buckets.items(), key=lambda kv: kv[0])
        },
        "note": (
            "Point→region assignment only — process each region independently "
            "so peak RAM tracks region size, not global N."
        ),
    }


def region_balance(assignments: Mapping[str, Sequence]) -> dict:
    """Load-balance stats over region→item lists."""
    counts = [len(v) for v in assignments.values()]
    total = sum(counts)
    return {
        "region_count": len(counts),
        "total_items": total,
        "counts": counts,
        "max": max(counts) if counts else 0,
        "min": min(counts) if counts else 0,
        "spread": (max(counts) - min(counts)) if counts else 0,
        "mean": (total / len(counts)) if counts else 0.0,
        "note": "Balance metric only — not a scheduler",
    }


def plan_from_iterable_points(
        points: Iterable[Mapping],
        *,
        base_zoom: int,
) -> dict:
    """Convenience: assign then summarize balance."""
    pts = list(points)
    assigned = assign_points_to_regions(pts, base_zoom=base_zoom)
    bal = region_balance(assigned.get("assignments") or {})
    return {**assigned, "balance": bal}
