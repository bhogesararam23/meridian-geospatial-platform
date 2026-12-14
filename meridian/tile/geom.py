"""Tile geometry preparation (GEO-0006 / M4, Workstream D).

Canonical geometry is NEVER modified — tile geometry is a reproducible
derived representation. Pipeline per feature per matrix:

    canonical WGS84 (lon/lat) geometry
      -> antimeridian cut (input-space ±180 split; applies to polar
         matrices too — see prepare_feature)
      -> pyproj transform to matrix CRS
      -> per-tile clip to bounds+buffer
      -> zoom-appropriate simplification
      -> quantize to MVT extent coordinates (y-up, origin tile bottom-left)

Invalid/untransformable geometry is excluded WITH a recorded reason —
never silently dropped.
"""
from __future__ import annotations

from dataclasses import dataclass

from shapely.geometry import shape as shp_shape
from shapely.geometry.base import BaseGeometry
from shapely import transform as shp_coord_transform
from shapely.ops import transform as shp_transform
import threading

import pyproj

from ..canonical.geometry import _has_antimeridian_edge
from .matrix import TileMatrix, WEBMERC_MAX_LAT

GEOM_PREP_VERSION = "1.1"

# simplification tolerance (projected meters) per zoom — roughly keeps
# ~1px at tile resolution; capped so low zooms stay light
_SIMPLIFY_PER_ZOOM = {0: 20000.0, 1: 10000.0, 2: 5000.0, 3: 2500.0,
                      4: 1200.0, 5: 600.0, 6: 300.0, 7: 150.0,
                      8: 80.0, 9: 40.0, 10: 20.0}
DEFAULT_SIMPLIFY = 10.0

# buffer around tile bounds for edge features (extent units -> meters)
TILE_BUFFER_M = 50.0


@dataclass
class PreparedFeature:
    feature: dict            # release feature dict (properties + geojson)
    matrix: TileMatrix
    geom_proj: BaseGeometry  # projected, clipped per-tile later
    bbox_proj: tuple         # minx,miny,maxx,maxy
    centroid_lat: float
    excluded: str | None = None


_tl = threading.local()


def _transformer(src_crs: str, dst_crs: str):
    """Cached Transformer (always_xy), one per thread per CRS pair.

    GEO-0011 M9-E: this used to be constructed inside _to_projected, i.e.
    once PER FEATURE — 4.2 ms each, 96 % of a tile partition (~645 s at
    114,631 features, repeated for every zoom). pyproj transformers are
    not thread-safe, hence thread-local rather than a shared lru_cache.
    """
    cache = _tl.__dict__.setdefault("cache", {})
    key = (src_crs, dst_crs)
    t = cache.get(key)
    if t is None:
        t = cache[key] = pyproj.Transformer.from_crs(
            src_crs, dst_crs, always_xy=True)
    return t


def _to_projected(geom: BaseGeometry, matrix: TileMatrix) -> BaseGeometry:
    """Transform a lon/lat shapely geom into the matrix projected CRS.

    Uses ``shapely.transform`` with one vectorised pyproj call per geometry
    part (not a per-vertex Python callback). lon/lat order via always_xy."""
    t = _transformer(matrix.lonlat_crs, matrix.proj_crs)
    return shp_coord_transform(geom, t.transform, interleaved=False)


def prepare_feature(feat: dict, matrix: TileMatrix) -> PreparedFeature | None:
    """Prepare one release feature for one matrix. Returns None when the
    feature does not belong to this matrix (latitude routing) — that is
    routing, not exclusion."""
    geom_j = feat.get("geometry")
    if not geom_j:
        return None
    try:
        geom = shp_shape(geom_j)
    except Exception:
        return PreparedFeature(feat, matrix, None, (0, 0, 0, 0), 0.0,
                               excluded="unparseable geometry")
    if geom.is_empty:
        return PreparedFeature(feat, matrix, None, (0, 0, 0, 0), 0.0,
                               excluded="empty geometry")

    # representative latitude for routing
    c = geom.centroid
    centroid_lat = c.y
    if not matrix.contains_latlon(c.x, c.y):
        return None  # belongs to another matrix

    g = geom
    # Split antimeridian-crossing edges BEFORE projection. The
    # discontinuity lives in the input lon/lat space at ±180 for EVERY
    # matrix: polar stereographic is continuous across the antimeridian,
    # so the split parts land adjacent in projected space and tile
    # correctly — skipping the split let crossing features project as
    # disk-spanning artifacts that tile clipping then mangled (GEO-0009).
    # canonical cut_antimeridian only handles unwrapped (>180) coords;
    # in-range ±179 jumps need the shift-and-clip splitter below.
    # Canonical geometry untouched.
    if _has_antimeridian_edge(g):
        g = _split_antimeridian(g)
        if g is None or g.is_empty:
            return PreparedFeature(feat, matrix, None, (0, 0, 0, 0),
                                   centroid_lat,
                                   excluded="antimeridian split emptied "
                                            "geometry")
    try:
        gp = _to_projected(g, matrix)
    except Exception as exc:  # noqa: BLE001
        return PreparedFeature(feat, matrix, None, (0, 0, 0, 0), centroid_lat,
                               excluded=f"projection failed: {exc}")
    if gp.is_empty:
        return PreparedFeature(feat, matrix, None, (0, 0, 0, 0), centroid_lat,
                               excluded="projection produced empty geometry")
    return PreparedFeature(feat, matrix, gp, gp.bounds, centroid_lat)


def _split_antimeridian(geom: BaseGeometry) -> BaseGeometry:
    """Split a lon/lat geometry whose edges jump across ±180 into parts
    inside [-180,180]. Shift negative longitudes +360 to unwrap, clip
    both sides of the 180 line, shift the overflow back. Returns a
    (Multi)Polygon/GeometryCollection or the original on failure."""
    from shapely.geometry import box
    from shapely.ops import transform as shp_transform, unary_union

    def _shift_neg(x, y, z=None):
        nx = x + 360.0 if x < 0 else x
        return (nx, y) if z is None else (nx, y, z)

    try:
        g_shift = shp_transform(_shift_neg, geom)
        world = box(-180.0, -90.0, 180.0, 90.0)
        east = g_shift.intersection(world)               # lon <= 180 part
        overflow = g_shift.intersection(box(180.0, -90.0, 540.0, 90.0))
        if overflow.is_empty:
            return geom if east.is_empty else east

        def _shift_back(x, y, z=None):
            nx = x - 360.0 if x >= 180.0 else x
            return (nx, y) if z is None else (nx, y, z)

        west = shp_transform(_shift_back, overflow)
        parts = [p for p in (east, west) if not p.is_empty]
        if not parts:
            return geom
        return unary_union(parts)
    except Exception:
        return geom


def clip_to_tile(geom: BaseGeometry, matrix: TileMatrix, z: int, x: int,
                 y: int, buffer_m: float = TILE_BUFFER_M) -> BaseGeometry | None:
    """Clip projected geometry to tile bounds + buffer. Returns None when
    nothing remains."""
    minx, miny, maxx, maxy = matrix.tile_bounds(z, x, y)
    minx -= buffer_m; maxx += buffer_m
    miny -= buffer_m; maxy += buffer_m
    from shapely.geometry import box
    tile_box = box(minx, miny, maxx, maxy)
    try:
        clipped = geom.intersection(tile_box)
    except Exception:
        return None
    if clipped.is_empty:
        return None
    return clipped


def simplify_for_zoom(geom: BaseGeometry, matrix: TileMatrix,
                      z: int) -> BaseGeometry:
    tol = _SIMPLIFY_PER_ZOOM.get(z, DEFAULT_SIMPLIFY)
    # never simplify below ~sub-pixel; tolerance already zoom-scaled
    try:
        return geom.simplify(tol, preserve_topology=True)
    except Exception:
        return geom


def to_mvt_coords(geom: BaseGeometry, matrix: TileMatrix, z: int, x: int,
                  y: int) -> BaseGeometry:
    """Quantize projected geometry into MVT extent coords.

    Output space: 0..extent, origin at tile BOTTOM-left, y increasing
    upward (math convention) — mapbox_vector_tile's default y-flip then
    produces spec-correct y-down wire coords.
    """
    minx, miny, maxx, maxy = matrix.tile_bounds(z, x, y)
    res = matrix.resolution(z)              # meters per pixel
    scale = matrix.extent / matrix.tile_px  # extent units per pixel (16)
    bx, by = minx, miny                     # bottom-left origin

    def _q(px, py, *rest):
        qx = (px - bx) / res * scale
        qy = (py - by) / res * scale
        return (qx, qy) + tuple(rest)

    from shapely.ops import transform as shp_transform
    return shp_transform(_q, geom)


def geom_to_geojson(geom: BaseGeometry):
    from shapely.geometry import mapping
    return mapping(geom)
