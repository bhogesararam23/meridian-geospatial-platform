"""Lon/lat AABB helpers including antimeridian wrapping."""
from __future__ import annotations

import math

# Match meridian.search.rank / meridian-geo sphere radius (metres).
_EARTH_RADIUS_M = 6_371_000.0


def _destination(lon: float, lat: float, bearing_deg: float,
                 distance_m: float) -> tuple[float, float]:
    """Spherical direct problem (parity with meridian_geo::destination_point)."""
    if distance_m < 0 or not math.isfinite(distance_m):
        raise ValueError("distance_m must be finite >= 0")
    delta = distance_m / _EARTH_RADIUS_M
    theta = math.radians(bearing_deg)
    phi1 = math.radians(lat)
    lambda1 = math.radians(lon)
    sin_phi1, cos_phi1 = math.sin(phi1), math.cos(phi1)
    sin_delta, cos_delta = math.sin(delta), math.cos(delta)
    phi2 = math.asin(sin_phi1 * cos_delta + cos_phi1 * sin_delta * math.cos(theta))
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * sin_delta * cos_phi1,
        cos_delta - sin_phi1 * math.sin(phi2),
    )
    lon2 = math.degrees(lambda2)
    lon2 = ((lon2 + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    return lon2, math.degrees(phi2)


def radius_bbox(lon: float, lat: float, radius_m: float
                ) -> tuple[float, float, float, float]:
    """Axis-aligned lon/lat box covering a great-circle radius.

    Uses cardinal destinations (N/E/S/W). Near the poles the box can
    span the full longitude range; wrapping (min_lon > max_lon) is
    returned when the circle crosses the antimeridian so callers can
    pass the result through ``split_lonlat_bbox``.
    """
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise ValueError("lon/lat out of range")
    if radius_m < 0 or not math.isfinite(radius_m):
        raise ValueError("radius_m must be finite >= 0")
    if radius_m == 0:
        return (lon, lat, lon, lat)

    north = _destination(lon, lat, 0.0, radius_m)
    east = _destination(lon, lat, 90.0, radius_m)
    south = _destination(lon, lat, 180.0, radius_m)
    west = _destination(lon, lat, 270.0, radius_m)

    max_lat = min(90.0, max(north[1], east[1], south[1], west[1]))
    min_lat = max(-90.0, min(north[1], east[1], south[1], west[1]))

    # Polar: circle reaches a pole → full longitude span.
    if max_lat >= 89.999999 or min_lat <= -89.999999:
        return (-180.0, min_lat, 180.0, max_lat)

    west_lon, east_lon = west[0], east[0]
    # Antimeridian: travelling west/east can reorder longitudes.
    if west_lon > east_lon:
        return (west_lon, min_lat, east_lon, max_lat)
    return (west_lon, min_lat, east_lon, max_lat)


def split_lonlat_bbox(min_lon: float, min_lat: float,
                      max_lon: float, max_lat: float) -> list[tuple[float, float, float, float]]:
    """Return 1–2 non-wrapping boxes.

    When ``min_lon > max_lon`` the box is treated as wrapping the
    antimeridian (Pacific-crossing viewboxes).
    """
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise ValueError("lat out of range")
    if min_lat >= max_lat:
        raise ValueError("min_lat must be < max_lat")
    if not (-180.0 <= min_lon <= 180.0 and -180.0 <= max_lon <= 180.0):
        raise ValueError("lon out of range")
    if min_lon <= max_lon:
        return [(min_lon, min_lat, max_lon, max_lat)]
    return [
        (min_lon, min_lat, 180.0, max_lat),
        (-180.0, min_lat, max_lon, max_lat),
    ]


def overlaps_any(doc_bbox: tuple, boxes: list[tuple]) -> bool:
    """True when ``doc_bbox`` (minx,miny,maxx,maxy) overlaps any box."""
    if not doc_bbox or any(v is None for v in doc_bbox):
        return False
    mnx, mny, mxx, mxy = doc_bbox
    for b in boxes:
        if mnx <= b[2] and mxx >= b[0] and mny <= b[3] and mxy >= b[1]:
            return True
    return False
