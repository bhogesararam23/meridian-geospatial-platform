"""Lon/lat AABB helpers including antimeridian wrapping."""
from __future__ import annotations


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
