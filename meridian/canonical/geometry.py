"""Geometry ingestion/normalization per GLOBAL_GEOMETRY_AND_CRS + ADR-0004.

Canonical storage semantics: WGS84 datum, longitude-first axis order
(CRS84 behaviour). PostGIS ``geometry(Geometry,4326)`` stores coordinates
in the order given; we always feed lon/lat and record the declaration
explicitly. Unknown CRS stays ``unknown`` and is excluded from spatial ops.

Antimeridian-crossing geometries are cut at ±180 on ingest
(``derivation='antimeridian_cut'``); the verbatim payload remains in
``source_geometry_wkb``. Fail-closed quarantine if the cut is unsafe.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from shapely import wkb as shapely_wkb
from shapely.geometry import shape as shp_shape
from shapely.geometry.base import BaseGeometry
from shapely.validation import make_valid

CANONICAL_CRS = "OGC:CRS84"  # lon/lat order; equivalent to EPSG:4326 reversed axes
CANONICAL_AXIS_ORDER = "lon_lat"
_VALID_AXIS_ORDERS = {"lon_lat", "lat_lon", "projected_xy", "unknown"}

AXIS_ORDERS = {"lon_lat", "lat_lon", "projected_xy", "unknown"}
CRS_STATUS = {"declared", "resolved", "unknown", "quarantined"}
VALIDITY = {"unchecked", "valid", "repaired", "invalid_quarantined"}
HEIGHT_TYPES = {"ellipsoidal", "orthometric", "unknown"}

# OGC axis-order trap: EPSG:4326 is officially lat/lon. If a source declares
# EPSG:4326 without axis-order evidence we must NOT silently assume lon/lat.
EPSG_4326_OFFICIAL_AXIS = "lat_lon"


@dataclass
class GeometryInput:
    """One geometry payload as received from a source or API boundary."""

    payload: Any  # GeoJSON-like mapping, WKB hex/bytes, or WKT
    payload_format: str  # "geojson" | "wkb" | "wkt"
    source_crs: str | None = None          # verbatim declared CRS identifier
    axis_order: str | None = None          # declared axis order
    height_type: str = "unknown"           # ellipsoidal | orthometric | unknown
    transform_hint: dict = field(default_factory=dict)


@dataclass
class NormalizedGeometry:
    """Result of the normalization boundary. ``geom`` is canonical lon/lat."""

    geom_wkb: bytes | None          # canonical WKB (lon/lat, 4326) or None if unparseable
    geom_geojson: dict | None
    source_wkb: bytes | None        # verbatim original geometry bytes
    source_crs: str | None
    axis_order: str | None
    crs_status: str
    canonical_crs: str = CANONICAL_CRS
    transform: dict = field(default_factory=dict)
    validity: str = "unchecked"
    validity_detail: str = ""
    height_type: str = "unknown"
    warnings: list[str] = field(default_factory=list)
    derivation: str = "direct"      # direct | axis_swap | repair | antimeridian_cut | crs_transform
    notes: list[str] = field(default_factory=list)

    def to_row(self) -> dict:
        return {
            "geom_wkb": self.geom_wkb,
            "source_geometry_wkb": self.source_wkb,
            "source_crs": self.source_crs,
            "axis_order": self.axis_order,
            "crs_status": self.crs_status,
            "transform": self.transform,
            "validity": self.validity,
            "height_type": self.height_type,
        }


# ---------------- parsing ----------------

def _geojson_geometry_dict(gj: Any) -> dict | None:
    """Extract a GeoJSON geometry object from payload / Feature wrapper."""
    if not isinstance(gj, dict):
        return None
    if gj.get("type") == "Feature" and isinstance(gj.get("geometry"), dict):
        return gj["geometry"]
    if "geometry" in gj and gj.get("type") != "Feature":
        # Non-Feature wrapper with a geometry key — still attempt geometry child.
        child = gj.get("geometry")
        return child if isinstance(child, dict) else None
    if "coordinates" in gj or gj.get("type") == "GeometryCollection":
        return gj
    return None


def _is_geojson_numeric(value: Any) -> bool:
    """True for JSON numbers only — bool is excluded though it is a Python int subclass."""
    if type(value) is bool:
        return False
    return isinstance(value, (int, float))


def _positions_equivalent(a: Any, b: Any) -> bool:
    if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)):
        return False
    if len(a) != len(b):
        return False
    return all(_is_geojson_numeric(x) and _is_geojson_numeric(y) and x == y for x, y in zip(a, b, strict=False))


def _validate_position(pos: Any, where: str) -> str | None:
    if not isinstance(pos, (list, tuple)):
        return f"{where}: position must be an array"
    if len(pos) < 2:
        return f"{where}: position must have at least two coordinate values"
    for idx, comp in enumerate(pos):
        if type(comp) is bool:
            return (f"{where}: coordinate component {idx} is boolean; "
                    "GeoJSON requires numeric coordinates")
        if isinstance(comp, str):
            return (f"{where}: coordinate component {idx} is string; "
                    "GeoJSON requires numeric coordinates")
        if not _is_geojson_numeric(comp):
            return (f"{where}: coordinate component {idx} has non-numeric "
                    f"type {type(comp).__name__}")
    return None


def _validate_linear_ring(ring: Any, where: str) -> str | None:
    if not isinstance(ring, (list, tuple)):
        return f"{where}: ring must be an array of positions"
    for pi, pos in enumerate(ring):
        err = _validate_position(pos, f"{where} position {pi}")
        if err:
            return err
    if ring and not _positions_equivalent(ring[0], ring[-1]):
        return f"{where}: linear ring is not closed (RFC 7946 §3.1.6)"
    return None


def _validate_geojson_coordinates(geom: dict) -> str | None:
    """Pre-validate coordinate arrays before Shapely coercion. Returns reason or None."""
    gtype = geom.get("type")
    if not gtype:
        return "missing GeoJSON type"
    if gtype == "GeometryCollection":
        for gi, child in enumerate(geom.get("geometries") or []):
            if not isinstance(child, dict):
                return f"GeometryCollection item {gi}: not an object"
            err = _validate_geojson_coordinates(child)
            if err:
                return err
        return None

    coords = geom.get("coordinates")
    if coords is None and gtype != "GeometryCollection":
        return f"{gtype}: missing coordinates"

    if gtype == "Point":
        return _validate_position(coords, "Point")
    if gtype == "MultiPoint":
        if not isinstance(coords, (list, tuple)):
            return "MultiPoint: coordinates must be an array"
        for pi, pos in enumerate(coords):
            err = _validate_position(pos, f"MultiPoint position {pi}")
            if err:
                return err
        return None
    if gtype == "LineString":
        if not isinstance(coords, (list, tuple)):
            return "LineString: coordinates must be an array"
        for pi, pos in enumerate(coords):
            err = _validate_position(pos, f"LineString position {pi}")
            if err:
                return err
        return None
    if gtype == "MultiLineString":
        if not isinstance(coords, (list, tuple)):
            return "MultiLineString: coordinates must be an array"
        for li, line in enumerate(coords):
            if not isinstance(line, (list, tuple)):
                return f"MultiLineString line {li}: must be an array"
            for pi, pos in enumerate(line):
                err = _validate_position(pos, f"MultiLineString line {li} position {pi}")
                if err:
                    return err
        return None
    if gtype == "Polygon":
        if not isinstance(coords, (list, tuple)):
            return "Polygon: coordinates must be an array"
        for ri, ring in enumerate(coords):
            err = _validate_linear_ring(ring, f"Polygon ring {ri}")
            if err:
                return err
        return None
    if gtype == "MultiPolygon":
        if not isinstance(coords, (list, tuple)):
            return "MultiPolygon: coordinates must be an array"
        for pi, poly in enumerate(coords):
            if not isinstance(poly, (list, tuple)):
                return f"MultiPolygon polygon {pi}: must be an array"
            for ri, ring in enumerate(poly):
                err = _validate_linear_ring(ring, f"MultiPolygon polygon {pi} ring {ri}")
                if err:
                    return err
        return None
    return None


def _to_shapely(gi: GeometryInput) -> tuple[BaseGeometry | None, bytes | None, str]:
    """Parse payload to shapely geom + verbatim WKB. Returns (geom, source_wkb, err)."""
    try:
        if gi.payload_format == "geojson":
            gj = gi.payload
            if isinstance(gj, str):
                gj = json.loads(gj)
            geom_dict = _geojson_geometry_dict(gj)
            if geom_dict is None:
                return None, None, "geojson payload is not a geometry or Feature"
            coord_err = _validate_geojson_coordinates(geom_dict)
            if coord_err:
                return None, None, coord_err
            geom = shp_shape(geom_dict)
            return geom, shapely_wkb.dumps(geom), ""
        if gi.payload_format == "wkb":
            p = gi.payload
            raw = bytes.fromhex(p) if isinstance(p, str) else bytes(p)
            geom = shapely_wkb.loads(raw)
            return geom, raw, ""
        if gi.payload_format == "wkt":
            from shapely import wkt as shapely_wkt

            geom = shapely_wkt.loads(gi.payload)
            return geom, shapely_wkb.dumps(geom), ""
        return None, None, f"unsupported payload_format {gi.payload_format!r}"
    except Exception as exc:  # noqa: BLE001 - boundary captures all parse failures
        return None, None, f"parse error: {exc}"


def _axis_swap_coords(geom: BaseGeometry) -> BaseGeometry:
    """Swap x/y on every coordinate (lat/lon -> lon/lat)."""
    from shapely.ops import transform as shp_transform

    def swap(x, y, z=None):
        return (y, x) if z is None else (y, x, z)

    return shp_transform(swap, geom)


def _has_antimeridian_edge(geom: BaseGeometry) -> bool:
    """True if any consecutive vertex pair jumps >180° in longitude —
    the signature of an antimeridian-crossing edge stored uncut."""
    gt = geom.geom_type
    if gt in ("LineString", "LinearRing"):
        coords = list(geom.coords)
    elif gt in ("Polygon",):
        coords = []
        for ring in (geom.exterior, *geom.interiors):
            coords.extend(ring.coords)
        # interior rings are separate loops; check each ring separately
        for ring in (geom.exterior, *geom.interiors):
            rc = list(ring.coords)
            for a, b in zip(rc, rc[1:], strict=False):
                if abs(b[0] - a[0]) > 180.0:
                    return True
        return False
    elif gt.startswith("Multi") or gt == "GeometryCollection":
        return any(_has_antimeridian_edge(g) for g in geom.geoms)
    else:
        return False
    for a, b in zip(coords, coords[1:], strict=False):
        if abs(b[0] - a[0]) > 180.0:
            return True
    return False


def _detect_antimeridian(geom: BaseGeometry) -> bool:
    """True if the geometry crosses the antimeridian: either an edge
    jumps >180° in longitude, or the bbox spans nearly the whole world
    (>350°, e.g. unwrapped coords)."""
    minx, miny, maxx, maxy = geom.bounds
    if (maxx - minx) > 350.0:
        return True
    return _has_antimeridian_edge(geom)


def _bbox(geom: BaseGeometry) -> tuple[float, float, float, float]:
    return geom.bounds


# ---------------- main entry ----------------

def normalize_geometry(gi: GeometryInput) -> NormalizedGeometry:
    out = NormalizedGeometry(
        geom_wkb=None,
        geom_geojson=None,
        source_wkb=None,
        source_crs=gi.source_crs,
        axis_order=gi.axis_order,
        crs_status="unknown",
        height_type=gi.height_type if gi.height_type in HEIGHT_TYPES else "unknown",
        transform=dict(gi.transform_hint),
    )

    geom, src_wkb, err = _to_shapely(gi)
    out.source_wkb = src_wkb
    if geom is None:
        out.validity = "invalid_quarantined"
        out.validity_detail = err or "unparseable geometry"
        out.notes.append("original input preserved; excluded from canonical geometry ops")
        return out

    if geom.is_empty:
        out.validity = "invalid_quarantined"
        out.validity_detail = "empty geometry"
        out.notes.append("empty geometry quarantined; original preserved")
        return out

    # ---- CRS / axis-order resolution ----
    crs = (gi.source_crs or "").strip()
    declared_axis = (gi.axis_order or "").strip() or None
    warnings: list[str] = []

    # axis_order is a closed vocabulary — an unrecognized declaration is
    # not evidence of anything; quarantine rather than silently treating
    # the payload as already-canonical (review 2, finding 3)
    if declared_axis and declared_axis not in _VALID_AXIS_ORDERS:
        out.crs_status = "quarantined"
        out.validity = "invalid_quarantined"
        out.validity_detail = (f"unrecognized axis_order {declared_axis!r}; "
                               "cannot establish canonical coordinates")
        out.warnings.append("axis_order outside closed vocabulary")
        if geom is not None:
            out.geom_wkb = shapely_wkb.dumps(geom)
        return out

    if not crs:
        out.crs_status = "unknown"
        out.validity = "invalid_quarantined"
        out.validity_detail = "no CRS declared; cannot establish canonical coordinates"
        out.warnings.append("unknown CRS: geometry excluded from spatial operations")
        out.geom_wkb = shapely_wkb.dumps(geom)  # keep parsed form for forensics
        return out

    crs_l = crs.lower()
    is_wgs84 = any(k in crs_l for k in ("4326", "crs84", "wgs84", "urn:ogc:def:crs:epsg::4326"))
    is_projected = any(k in crs_l for k in ("3857", "326", "327", "utm", "3035", "2154")) or "epsg:" in crs_l and not is_wgs84

    if is_wgs84:
        # EPSG:4326 official axis order is lat/lon; CRS84 is lon/lat.
        if "crs84" in crs_l:
            axis = declared_axis or CANONICAL_AXIS_ORDER
            out.crs_status = "resolved"
        elif declared_axis == "lat_lon" or (declared_axis is None and "epsg:4326" in crs_l):
            axis = "lat_lon"
            warnings.append(
                "EPSG:4326 declared without axis-order evidence; official axis "
                "order is lat/lon — applied swap to canonical lon/lat"
            )
            out.crs_status = "resolved"
        else:
            axis = declared_axis or CANONICAL_AXIS_ORDER
            if declared_axis is None:
                warnings.append(
                    "EPSG:4326 declared; assuming lon/lat per common usage — "
                    "record as assumption, verify against source docs"
                )
            out.crs_status = "resolved"
        out.axis_order = axis
        if axis == "lat_lon":
            if geom.has_m:
                # shapely.ops.transform drops the M flag (M becomes Z) —
                # swapping would silently corrupt measures (review 2, f5)
                out.crs_status = "quarantined"
                out.validity = "invalid_quarantined"
                out.validity_detail = ("geometry has M-ordinates; axis "
                                       "swap not applied")
                out.warnings.append("XYM geometry quarantined: M would "
                                    "be misread as Z by the swap")
                out.geom_wkb = shapely_wkb.dumps(geom)
                return out
            geom = _axis_swap_coords(geom)
            out.derivation = "axis_swap"
        elif axis == "unknown":
            out.crs_status = "quarantined"
            out.warnings.append("axis order unknown; geometry quarantined")
    elif is_projected:
        # Non-WGS84: cannot transform without PROJ pipeline; preserve + quarantine
        # unless caller supplies transform hint producing WGS84.
        out.crs_status = "quarantined"
        out.validity = "invalid_quarantined"
        out.validity_detail = f"projected CRS {crs!r} requires transformation; not auto-applied"
        out.warnings.append("projected CRS not transformed in M2 boundary; preserved verbatim")
        out.geom_wkb = shapely_wkb.dumps(geom)
        return out
    else:
        out.crs_status = "unknown"
        out.validity = "invalid_quarantined"
        out.validity_detail = f"unrecognized CRS {crs!r}"
        out.geom_wkb = shapely_wkb.dumps(geom)
        return out

    # ---- antimeridian: cut at ±180 for canonical storage (issue #44) ----
    # Uncut crossings are ~358°-wide planar envelopes; never flag them valid.
    # Verbatim original remains in source_wkb / source_geometry_wkb.
    if _detect_antimeridian(geom):
        cut, cut_err = _try_cut_antimeridian(geom)
        if cut is None:
            out.validity = "invalid_quarantined"
            out.validity_detail = (
                "antimeridian-crossing geometry could not be cut safely; "
                f"quarantined uncut ({cut_err or 'empty or residual crossing'})"
            )
            out.notes.append(
                "antimeridian crossing left uncut; fail-closed quarantine — "
                "verbatim original preserved in source_geometry_wkb"
            )
            out.warnings.append(
                "antimeridian-crossing geometry quarantined (cut failed)"
            )
            out.warnings.extend(warnings)
            out.geom_wkb = shapely_wkb.dumps(geom)
            return out
        geom = cut
        out.derivation = "antimeridian_cut"
        out.notes.append(
            "antimeridian crossing cut at ±180 into Multi geometry; "
            "verbatim original preserved in source_geometry_wkb"
        )
        out.warnings.append(
            "antimeridian crossing normalized via cut at ±180"
        )

    minx, miny, maxx, maxy = _bbox(geom)
    if miny < -90 or maxy > 90 or minx < -180 or maxx > 180:
        # Out-of-domain coordinates cannot be stored meaningfully in the
        # canonical EPSG:4326 geometry column — planar ops and GeoJSON
        # export would silently misbehave (review 2, finding 4).
        out.validity = "invalid_quarantined"
        out.validity_detail = (f"coordinate extent out of WGS84 range: "
                               f"{_bbox(geom)}")
        out.warnings.append("out-of-range coordinates quarantined; "
                            "original preserved in source payload")
        out.geom_wkb = shapely_wkb.dumps(geom)
        return out

    # ---- validity ----
    if not geom.is_valid:
        out.validity_detail = shapely_validation_reason(geom)
        # preserve original; repair creates a NEW derived version (caller decides)
        out.validity = "invalid_quarantined"
        out.warnings.append(f"invalid geometry ({out.validity_detail}); quarantined, original preserved")
        out.geom_wkb = shapely_wkb.dumps(geom)
        return out

    out.validity = "valid"
    out.geom_wkb = shapely_wkb.dumps(geom)
    try:
        out.geom_geojson = wkb_to_geojson(out.geom_wkb)
    except Exception:
        out.geom_geojson = None
    out.warnings.extend(warnings)
    return out


def shapely_validation_reason(geom: BaseGeometry) -> str:
    from shapely.validation import explain_validity

    try:
        return str(explain_validity(geom))
    except Exception:
        return "invalid (reason unavailable)"


def _wkb_to_geojson(wkb_bytes: bytes) -> str:
    from shapely.geometry import mapping

    return json.dumps(mapping(shapely_wkb.loads(wkb_bytes)))


def repair_geometry(wkb_bytes: bytes) -> tuple[bytes, str]:
    """Produce a repaired geometry via shapely.make_valid. Returns (wkb, method)."""
    geom = shapely_wkb.loads(wkb_bytes)
    fixed = make_valid(geom)
    return shapely_wkb.dumps(fixed), "shapely.make_valid(GEOSMakeValid)"


def _max_part_lon_span(geom: BaseGeometry) -> float:
    """Largest planar longitude span of any leaf geometry part."""
    if geom.is_empty:
        return 0.0
    gt = geom.geom_type
    if gt.startswith("Multi") or gt == "GeometryCollection":
        spans = [_max_part_lon_span(g) for g in geom.geoms if not g.is_empty]
        return max(spans) if spans else 0.0
    minx, _, maxx, _ = geom.bounds
    return maxx - minx


def _try_cut_antimeridian(geom: BaseGeometry) -> tuple[BaseGeometry | None, str]:
    """Cut antimeridian-crossing geometry; None + reason on failure."""
    try:
        cut = cut_antimeridian(geom)
    except Exception as exc:  # noqa: BLE001 - boundary must fail closed
        return None, f"cut raised: {exc}"
    if cut is None or cut.is_empty:
        return None, "cut produced empty geometry"
    if _has_antimeridian_edge(cut):
        return None, "cut left residual antimeridian edge jump"
    # Union envelope of ±180 parts is still ~360° wide; require each part
    # to be a narrow strip (<180°), not a globe-spanning smear.
    if _max_part_lon_span(cut) >= 180.0:
        return None, (f"cut part longitude span {_max_part_lon_span(cut):.1f}° "
                      "still spans ≥180°")
    if not cut.is_valid:
        return None, f"cut geometry invalid: {shapely_validation_reason(cut)}"
    return cut, ""


def cut_antimeridian(geom: BaseGeometry) -> BaseGeometry:
    """Split a geometry crossing the antimeridian into lon∈[-180,180] parts.

    Handles both in-range edge jumps (e.g. 179→−179) and unwrapped
    longitudes (|lon|>180). Returns MultiPolygon / MultiLineString /
    GeometryCollection of world-clipped pieces suitable for canonical
    storage (``derivation='antimeridian_cut'``) and tile prep.
    """
    from shapely.geometry import box
    from shapely.ops import transform as shp_transform, unary_union

    # In-range ±180 edge jumps: unwrap negative longitudes, clip both
    # sides of the 180° meridian, then rewrap the overflow (same approach
    # as the former tile._split_antimeridian helper).
    if _has_antimeridian_edge(geom):
        def _shift_neg(x, y, z=None):
            nx = x + 360.0 if x < 0 else x
            return (nx, y) if z is None else (nx, y, z)

        g_shift = shp_transform(_shift_neg, geom)
        world = box(-180.0, -90.0, 180.0, 90.0)
        east = g_shift.intersection(world)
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

    # Unwrapped longitudes outside [-180,180]: clip to world and merge
    # the shifted copy that lands back in-domain.
    world = box(-180.0, -90.0, 180.0, 90.0)
    clipped = geom.intersection(world)
    minx, _, maxx, _ = geom.bounds
    if maxx > 180:
        shifted = _shift_longitude(geom, -360)
        clipped = unary_union([clipped, shifted.intersection(world)])
    elif minx < -180:
        shifted = _shift_longitude(geom, 360)
        clipped = unary_union([clipped, shifted.intersection(world)])
    if clipped.is_empty:
        return geom
    return clipped


def _shift_longitude(geom: BaseGeometry, delta: float) -> BaseGeometry:
    from shapely.ops import transform as shp_transform

    return shp_transform(lambda x, y, z=None: (x + delta, y) if z is None else (x + delta, y, z), geom)


def geojson_to_wkb(geojson: dict | str) -> bytes:
    """Canonical-agnostic GeoJSON→WKB; caller must have resolved axis order."""
    return shapely_wkb.dumps(shp_shape(json.loads(geojson) if isinstance(geojson, str) else geojson))


def wkb_to_geojson(wkb_bytes: bytes) -> dict:
    from shapely.geometry import mapping

    return json.loads(json.dumps(mapping(shapely_wkb.loads(wkb_bytes))))


def geometry_meta(wkb_bytes: bytes) -> dict:
    """Type/CRS envelope metadata for storage alongside geometry."""
    geom = shapely_wkb.loads(wkb_bytes)
    gtype = geom.geom_type
    minx, miny, maxx, maxy = geom.bounds
    return {
        "type": gtype,
        "has_z": geom.has_z,
        "bbox": [minx, miny, maxx, maxy],
        "area_or_length": getattr(geom, "area", None) if gtype in ("Polygon", "MultiPolygon") else None,
    }
