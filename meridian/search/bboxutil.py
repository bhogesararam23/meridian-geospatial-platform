"""Lon/lat AABB helpers including antimeridian wrapping."""
from __future__ import annotations

import math

# Match meridian.search.rank / meridian-geo sphere radius (metres).
_EARTH_RADIUS_M = 6_371_000.0


def haversine_batch_m(pairs: list) -> list[float]:
    """Batch great-circle distances (metres) for ``[lon1,lat1,lon2,lat2]`` rows.

    Parity with ``meridian_geo::haversine_batch_m``.
    """
    from .rank import _haversine_m

    return [
        _haversine_m(float(p[0]), float(p[1]), float(p[2]), float(p[3]))
        for p in pairs
    ]


def normalize_lon(lon: float) -> float:
    """Normalize longitude into ``[-180, 180]``.

    Parity with ``meridian_geo::normalize_lon``. Uses truncating remainder
    semantics (Rust ``%`` on floats) so ``-180`` stays ``-180`` rather than
    flipping to ``180`` under Python's floor-mod.
    """
    x = math.fmod(lon, 360.0)
    if x > 180.0:
        x -= 360.0
    elif x < -180.0:
        x += 360.0
    return x


def destination_point(lon: float, lat: float, bearing_deg: float,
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

    Lat extremes use angular distance δ = radius/R. Lon half-width uses
    ``asin(sin(δ) / cos(φ))`` so high-latitude circles are not under-covered
    (cardinal destinations alone miss lon extremes near the poles). When
    the circle contains a pole or Δlon ≥ 180°, the box spans full
    longitude. Wrapping (min_lon > max_lon) is returned when the circle
    crosses the antimeridian so callers can use ``split_lonlat_bbox``.
    """
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise ValueError("lon/lat out of range")
    if radius_m < 0 or not math.isfinite(radius_m):
        raise ValueError("radius_m must be finite >= 0")
    if radius_m == 0:
        return (lon, lat, lon, lat)

    delta = radius_m / _EARTH_RADIUS_M
    lat_rad = math.radians(lat)
    min_lat = max(-90.0, math.degrees(lat_rad - delta))
    max_lat = min(90.0, math.degrees(lat_rad + delta))

    # Circle reaches a pole → every longitude is inside the band.
    if abs(lat_rad) + delta >= (math.pi / 2.0) - 1e-12:
        return (-180.0, min_lat, 180.0, max_lat)

    cos_lat = math.cos(lat_rad)
    if cos_lat <= 1e-15:
        return (-180.0, min_lat, 180.0, max_lat)
    arg = math.sin(delta) / cos_lat
    if arg >= 1.0 - 1e-15:
        return (-180.0, min_lat, 180.0, max_lat)
    dlon = math.degrees(math.asin(min(1.0, arg)))

    west = lon - dlon
    east = lon + dlon
    if west < -180.0 or east > 180.0:
        # Normalize into wrapping form: min_lon > max_lon.
        west_n = ((west + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
        east_n = ((east + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
        if west_n > east_n:
            return (west_n, min_lat, east_n, max_lat)
        # Full-world after normalize (rare numerical edge).
        return (-180.0, min_lat, 180.0, max_lat)
    return (west, min_lat, east, max_lat)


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


def filter_points_in_radius(points: list, lon: float, lat: float,
                            radius_m: float, *,
                            prefilter: bool = False) -> list[int]:
    """Indices of points within ``radius_m`` of ``(lon, lat)`` (inclusive).

    Parity with ``meridian_geo::filter_points_in_radius`` when
    ``prefilter=False``. With ``prefilter=True``, candidates are first
    restricted to ``radius_bbox`` (split for antimeridian) before the
    exact haversine test — same results, fewer distance evaluations on
    large point sets. Research helper — not a substitute for
    PostGIS ST_DWithin.
    """
    from .rank import _haversine_m

    if not math.isfinite(radius_m) or radius_m < 0:
        return []
    if prefilter and points:
        boxes = split_lonlat_bbox(*radius_bbox(lon, lat, radius_m))
        cand = filter_points_in_boxes(points, boxes)
        return [
            i for i in cand
            if _haversine_m(lon, lat, float(points[i][0]), float(points[i][1]))
            <= radius_m
        ]
    out = []
    for i, p in enumerate(points):
        if _haversine_m(lon, lat, float(p[0]), float(p[1])) <= radius_m:
            out.append(i)
    return out


def filter_points_in_aabb(points: list, min_lon: float, min_lat: float,
                          max_lon: float, max_lat: float) -> list[int]:
    """Indices of points inside an inclusive lon/lat AABB.

    Does not unwrap antimeridian wraps (``min_lon > max_lon``) — split
    first with ``split_lonlat_bbox`` or use ``filter_points_in_boxes``.
    Parity with ``meridian_geo::filter_points_in_aabb``.
    """
    if min_lon > max_lon:
        raise ValueError("wrapping AABB not supported; split first")
    out = []
    for i, p in enumerate(points):
        lon, lat = float(p[0]), float(p[1])
        if min_lon <= lon <= max_lon and min_lat <= lat <= max_lat:
            out.append(i)
    return out


def filter_points_in_boxes(points: list, boxes: list[tuple]) -> list[int]:
    """Indices of points inside any non-wrapping AABB in ``boxes``.

    Useful after ``split_lonlat_bbox`` / ``radius_bbox`` for antimeridian
    viewboxes. Order-preserving, de-duplicated.
    """
    seen: set[int] = set()
    out: list[int] = []
    for box in boxes:
        for i in filter_points_in_aabb(points, box[0], box[1], box[2], box[3]):
            if i not in seen:
                seen.add(i)
                out.append(i)
    return out


_RHUMB_EPS = 1e-12


def rhumb_destination(lon: float, lat: float, bearing_deg: float,
                      distance_m: float) -> tuple[float, float]:
    """Loxodrome destination (parity with meridian_geo::rhumb_destination).

    Research helper — not used by routing costs or search ranking.
    """
    if distance_m == 0:
        return lon, lat
    if distance_m < 0 or not math.isfinite(distance_m):
        raise ValueError("distance_m must be finite >= 0")
    delta = distance_m / _EARTH_RADIUS_M
    theta = math.radians(bearing_deg)
    phi1 = math.radians(lat)
    phi2 = phi1 + delta * math.cos(theta)
    half_pi = math.pi / 2.0
    phi2 = max(-half_pi + _RHUMB_EPS, min(half_pi - _RHUMB_EPS, phi2))
    d_psi = (math.log(math.tan(phi2 / 2.0 + math.pi / 4.0))
             - math.log(math.tan(phi1 / 2.0 + math.pi / 4.0)))
    q = ((phi2 - phi1) / d_psi) if abs(d_psi) > _RHUMB_EPS else math.cos(phi1)
    d_lambda = delta * math.sin(theta) / q
    lon2 = lon + math.degrees(d_lambda)
    lon2 = ((lon2 + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    return lon2, math.degrees(phi2)


def rhumb_distance_m(lon_a: float, lat_a: float,
                     lon_b: float, lat_b: float) -> float:
    """Rhumb distance metres (parity with meridian_geo::rhumb_distance_m)."""
    phi1 = math.radians(lat_a)
    phi2 = math.radians(lat_b)
    d_lambda = math.radians(lon_b - lon_a)
    if d_lambda > math.pi:
        d_lambda -= 2.0 * math.pi
    elif d_lambda < -math.pi:
        d_lambda += 2.0 * math.pi
    d_phi = phi2 - phi1
    d_psi = (math.log(math.tan(phi2 / 2.0 + math.pi / 4.0))
             - math.log(math.tan(phi1 / 2.0 + math.pi / 4.0)))
    q = (d_phi / d_psi) if abs(d_psi) > _RHUMB_EPS else math.cos(phi1)
    delta = math.hypot(d_phi, q * d_lambda)
    return delta * _EARTH_RADIUS_M


def rhumb_bearing_deg(lon_a: float, lat_a: float,
                      lon_b: float, lat_b: float) -> float:
    """Initial rhumb bearing degrees 0..360."""
    phi1 = math.radians(lat_a)
    phi2 = math.radians(lat_b)
    d_lambda = math.radians(lon_b - lon_a)
    if d_lambda > math.pi:
        d_lambda -= 2.0 * math.pi
    elif d_lambda < -math.pi:
        d_lambda += 2.0 * math.pi
    d_psi = (math.log(math.tan(phi2 / 2.0 + math.pi / 4.0))
             - math.log(math.tan(phi1 / 2.0 + math.pi / 4.0)))
    theta = math.atan2(d_lambda, d_psi)
    return (math.degrees(theta) + 360.0) % 360.0


def expand_lonlat_bbox(min_lon: float, min_lat: float,
                       max_lon: float, max_lat: float,
                       meters: float) -> list[tuple[float, float, float, float]]:
    """Expand a lon/lat AABB by ``meters`` using spherical radius boxes.

    Takes the union of ``radius_bbox`` at the four corners (and box centre)
    then ``split_lonlat_bbox``. Wrapping boxes are supported. Research /
    search-buffer helper — not a substitute for geography ST_Buffer.
    """
    if meters < 0 or not math.isfinite(meters):
        raise ValueError("meters must be finite >= 0")
    if meters == 0:
        return split_lonlat_bbox(min_lon, min_lat, max_lon, max_lat)
    # For wrapping inputs, expand each non-wrapping part separately.
    parts = split_lonlat_bbox(min_lon, min_lat, max_lon, max_lat)
    out: list[tuple[float, float, float, float]] = []
    for mnx, mny, mxx, mxy in parts:
        samples = [
            (mnx, mny), (mxx, mny), (mnx, mxy), (mxx, mxy),
            ((mnx + mxx) / 2.0, (mny + mxy) / 2.0),
        ]
        west = east = None
        south = 90.0
        north = -90.0
        wrapping = False
        for lon, lat in samples:
            w, s, e, n = radius_bbox(lon, lat, meters)
            south = min(south, s)
            north = max(north, n)
            if w > e:
                wrapping = True
            if west is None or east is None:
                west, east = w, e
            else:
                # Merge in lon space; if either side wraps, force wrap merge.
                if wrapping or w > e or west > east:
                    wrapping = True
                    # Expand wrapping envelope: take min of wests, max of easts
                    # in wrapping form is awkward — fall back to full lon.
                    west, east = -180.0, 180.0
                else:
                    west = min(west, w)
                    east = max(east, e)
        if west is None or east is None:
            continue
        if wrapping or west > east:
            out.extend(split_lonlat_bbox(-180.0, south, 180.0, north))
        else:
            out.extend(split_lonlat_bbox(west, south, east, north))
    # Deduplicate identical boxes.
    seen = set()
    uniq = []
    for b in out:
        if b not in seen:
            seen.add(b)
            uniq.append(b)
    return uniq


def densify_geodesic(coords: list, max_step_m: float) -> list[tuple[float, float]]:
    """Insert GC points so consecutive vertices are ≤ ``max_step_m``.

    Parity with ``meridian_geo::densify_geodesic``. Research helper.
    """
    from .rank import _haversine_m

    pts = [(float(p[0]), float(p[1])) for p in coords]
    if len(pts) < 2 or not math.isfinite(max_step_m) or max_step_m <= 0:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        d = _haversine_m(a[0], a[1], b[0], b[1])
        if d <= max_step_m:
            out.append(b)
            continue
        n = max(1, math.ceil(d / max_step_m))
        brg = _bearing_deg(a[0], a[1], b[0], b[1])
        for k in range(1, n):
            dist = d * k / n
            out.append(destination_point(a[0], a[1], brg, dist))
        out.append(b)
    return out


def corridor_aabb_geodesic(coords: list, max_step_m: float
                           ) -> tuple[float, float, float, float] | None:
    """AABB of a geodesic-densified polyline (captures GC latitude bulge).

    Parity with ``meridian_geo::corridor_aabb_geodesic``. Empty → ``None``.
    """
    dense = densify_geodesic(coords, max_step_m)
    return coords_aabb(dense)


def densify_rhumb(coords: list, max_step_m: float) -> list[tuple[float, float]]:
    """Insert rhumb points so consecutive vertices are ≤ ``max_step_m``.

    Parity with ``meridian_geo::densify_rhumb``. Research helper.
    """
    pts = [(float(p[0]), float(p[1])) for p in coords]
    if len(pts) < 2 or not math.isfinite(max_step_m) or max_step_m <= 0:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        d = rhumb_distance_m(a[0], a[1], b[0], b[1])
        if d <= max_step_m:
            out.append(b)
            continue
        n = max(1, math.ceil(d / max_step_m))
        brg = rhumb_bearing_deg(a[0], a[1], b[0], b[1])
        for k in range(1, n):
            dist = d * k / n
            out.append(rhumb_destination(a[0], a[1], brg, dist))
        out.append(b)
    return out


def initial_bearing_deg(lon1: float, lat1: float,
                        lon2: float, lat2: float) -> float:
    """Initial great-circle bearing degrees (0..360).

    Parity with ``meridian_geo::bearing_deg``. Public alias of the
    internal helper used by densify / track / destination helpers.
    """
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def final_bearing_deg(lon1: float, lat1: float,
                      lon2: float, lat2: float) -> float:
    """Arrival bearing degrees 0..360 of great-circle a→b at ``b``.

    Parity with ``meridian_geo::final_bearing_deg``.
    """
    return (initial_bearing_deg(lon2, lat2, lon1, lat1) + 180.0) % 360.0


def geodesic_midpoint(lon1: float, lat1: float,
                      lon2: float, lat2: float) -> tuple[float, float]:
    """Great-circle midpoint (half haversine along initial bearing).

    Parity with ``meridian_geo::midpoint``. Also equals
    ``interpolate_geodesic(..., 0.5)``.
    """
    from .rank import _haversine_m

    dist = _haversine_m(lon1, lat1, lon2, lat2)
    if dist == 0.0:
        return lon1, lat1
    brg = initial_bearing_deg(lon1, lat1, lon2, lat2)
    return destination_point(lon1, lat1, brg, dist / 2.0)


def coords_aabb(points: list) -> tuple[float, float, float, float] | None:
    """Axis-aligned lon/lat bbox of a coordinate list (inclusive).

    Returns ``None`` for empty input. Does not unwrap antimeridian —
    longitudes are used as given. Parity with ``meridian_geo::coords_aabb``.
    """
    if not points:
        return None
    mnx = mxx = float(points[0][0])
    mny = mxy = float(points[0][1])
    for p in points[1:]:
        lon, lat = float(p[0]), float(p[1])
        mnx = min(mnx, lon)
        mxx = max(mxx, lon)
        mny = min(mny, lat)
        mxy = max(mxy, lat)
    return mnx, mny, mxx, mxy


def polyline_length_m(coords: list) -> float:
    """Sum of haversine segment lengths (search Earth radius).

    Parity with ``meridian_geo::polyline_length_m``. For routing network
    lengths use ``meridian.routing.network.path_length_m``.
    """
    from .rank import _haversine_m

    if len(coords) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(coords)):
        a, b = coords[i - 1], coords[i]
        total += _haversine_m(float(a[0]), float(a[1]), float(b[0]), float(b[1]))
    return total


def _bearing_deg(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Internal alias — prefer ``initial_bearing_deg`` in new call sites."""
    return initial_bearing_deg(lon1, lat1, lon2, lat2)


def cross_track_m(lon_a: float, lat_a: float,
                  lon_b: float, lat_b: float,
                  lon_p: float, lat_p: float) -> float:
    """Signed cross-track distance (m) of ``p`` relative to great-circle a→b.

    Positive = right of the path when travelling a→b (clockwise-from-N).
    Parity with ``meridian_geo::cross_track_m``. Research / snap-QC helper —
    production offline snap remains planar equirectangular.
    """
    from .rank import _haversine_m

    d13 = _haversine_m(lon_a, lat_a, lon_p, lat_p) / _EARTH_RADIUS_M
    b13 = math.radians(_bearing_deg(lon_a, lat_a, lon_p, lat_p))
    b12 = math.radians(_bearing_deg(lon_a, lat_a, lon_b, lat_b))
    return math.sin(d13) * math.sin(b13 - b12) * _EARTH_RADIUS_M


def along_track_m(lon_a: float, lat_a: float,
                  lon_b: float, lat_b: float,
                  lon_p: float, lat_p: float) -> float:
    """Along-track distance (m) from ``a`` toward ``b`` to the GC foot of ``p``.

    Signed via atan2 (negative when behind ``a``). Parity with
    ``meridian_geo::along_track_m``.
    """
    from .rank import _haversine_m

    d13 = _haversine_m(lon_a, lat_a, lon_p, lat_p) / _EARTH_RADIUS_M
    b13 = math.radians(_bearing_deg(lon_a, lat_a, lon_p, lat_p))
    b12 = math.radians(_bearing_deg(lon_a, lat_a, lon_b, lat_b))
    delta_at = math.atan2(math.sin(d13) * math.cos(b13 - b12), math.cos(d13))
    return delta_at * _EARTH_RADIUS_M


def closest_on_segment(lon_a: float, lat_a: float,
                       lon_b: float, lat_b: float,
                       lon_p: float, lat_p: float) -> tuple[float, float]:
    """Closest point on the great-circle *segment* a→b to ``p``.

    Parity with ``meridian_geo::closest_on_segment``.
    """
    from .rank import _haversine_m

    ab = _haversine_m(lon_a, lat_a, lon_b, lat_b)
    if ab == 0.0:
        return lon_a, lat_a
    along = along_track_m(lon_a, lat_a, lon_b, lat_b, lon_p, lat_p)
    along = max(0.0, min(ab, along))
    brg = _bearing_deg(lon_a, lat_a, lon_b, lat_b)
    return destination_point(lon_a, lat_a, brg, along)


def interpolate_geodesic(lon_a: float, lat_a: float,
                         lon_b: float, lat_b: float,
                         fraction: float) -> tuple[float, float]:
    """Point at fraction ``t`` ∈ [0, 1] along the great-circle a→b.

    Parity with ``meridian_geo::interpolate_geodesic``. ``t`` outside
    [0, 1] is clamped. Research helper for densify / route viz.
    """
    from .rank import _haversine_m

    if not math.isfinite(fraction):
        raise ValueError("fraction must be finite")
    t = max(0.0, min(1.0, fraction))
    if t == 0.0:
        return lon_a, lat_a
    if t == 1.0:
        return lon_b, lat_b
    dist = _haversine_m(lon_a, lat_a, lon_b, lat_b)
    if dist == 0.0:
        return lon_a, lat_a
    brg = _bearing_deg(lon_a, lat_a, lon_b, lat_b)
    return destination_point(lon_a, lat_a, brg, dist * t)


def interpolate_rhumb(lon_a: float, lat_a: float,
                      lon_b: float, lat_b: float,
                      fraction: float) -> tuple[float, float]:
    """Point at fraction ``t`` ∈ [0, 1] along the rhumb a→b.

    Parity with ``meridian_geo::interpolate_rhumb``.
    """
    if not math.isfinite(fraction):
        raise ValueError("fraction must be finite")
    t = max(0.0, min(1.0, fraction))
    if t == 0.0:
        return lon_a, lat_a
    if t == 1.0:
        return lon_b, lat_b
    dist = rhumb_distance_m(lon_a, lat_a, lon_b, lat_b)
    if dist == 0.0:
        return lon_a, lat_a
    brg = rhumb_bearing_deg(lon_a, lat_a, lon_b, lat_b)
    return rhumb_destination(lon_a, lat_a, brg, dist * t)


def spherical_ring_area_m2(ring: list[tuple[float, float] | list[float]]) -> float:
    """Chamberlain–Duquette spherical ring area (m²).

    Parity with ``meridian_geo::spherical_ring_area_m2``. Research helper —
    PostGIS geography remains authoritative for stored features.
    """
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        return 0.0
    total = 0.0
    n = len(pts)
    for i in range(n):
        lon1, lat1 = pts[i]
        lon2, lat2 = pts[(i + 1) % n]
        d_lon = math.radians(lon2 - lon1)
        if d_lon > math.pi:
            d_lon -= 2.0 * math.pi
        elif d_lon < -math.pi:
            d_lon += 2.0 * math.pi
        total += d_lon * (math.sin(math.radians(lat1))
                          + math.sin(math.radians(lat2)))
    return abs(total) * _EARTH_RADIUS_M * _EARTH_RADIUS_M / 2.0
