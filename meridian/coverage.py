"""Persistent measured spatial coverage + gap attribution
(GEO-0011 M9-D).

Builds a Web-Mercator cell index from the ACTUAL points of a layer
(bulk-staged source records, or an active search generation) and answers
coverage / gap questions from it. Everything is set-based SQL: memory is
independent of feature count (validated on 13.5M staged points).

Semantics
- A cell is `served` when the active search generations hold at least
  one point of that cell; `staged` when bulk-staged source data does.
- unserved = staged > 0 and served == 0   (promotable gap)
- no_source = reported separately: cells with neither are simply absent
  from the index — the index never fabricates coverage.
- Points with |lat| > 85.0511 cannot be tiled in Web Mercator; they are
  counted in coverage_builds.features_out_of_range, never dropped
  silently.
"""
from __future__ import annotations

MAX_LAT = 85.0511287798
BASE_ZOOM = 8

# Explicit coverage states (GEO-0015 / Workstream G): never conflate
# staged existence with published, API-served, or independently verified data.
COVERAGE_STATES = (
    "exists",
    "published",
    "api_available",
    "verified",
    "incomplete",
    "unavailable",
)


# Entity / search classes treated as administrative or address evidence.
# Counts use these allowlists so a gazetteer "place" is not assumed to be
# an address, and an unadmitted address source cannot inflate coverage.
ADMIN_ENTITY_CLASSES = (
    "country",
    "region",
    "administrative",
    "admin",
    "admin_boundary",
    "boundary",
    "first_order_admin",
    "admin_boundary_level_0",
    "admin_boundary_level_1",
    "admin_boundary_level_2",
)
ADDRESS_ENTITY_CLASSES = (
    "address",
    "address_point",
)
BUILDING_ENTITY_CLASSES = (
    "building",
)
ADMIN_SEARCH_FEATURE_TYPES = ("country", "region")
ADDRESS_SEARCH_FEATURE_TYPES = ("address",)


def classify_coverage_dimensions(
    *,
    vector_tilesets: list[dict] | None = None,
    raster_tilesets: list[dict] | None = None,
    routing: dict | None = None,
    search: dict | None = None,
    address_count: int = 0,
    address_search_doc_count: int = 0,
    admin_entity_count: int = 0,
    admin_search_doc_count: int = 0,
    building_count: int = 0,
    building_search_doc_count: int = 0,
    staged_building_count: int = 0,
    staged_only_count: int = 0,
    staged_admin_count: int | None = None,
    published_dataset_count: int = 0,
    independently_verified_datasets: int = 0,
    known_gaps: list[str] | None = None,
) -> dict:
    """Build a multi-dimensional coverage report distinguishing
    exists / published / api_available / verified / incomplete / unavailable.

    Address coverage stays ``unavailable`` unless ``address_count`` > 0.
    Staged or unadmitted address sources must not be reported as published.
    Administrative coverage distinguishes staged (exists), canonical
    (published), and search-served (api_available).
    """
    vt = list(vector_tilesets or [])
    rt = list(raster_tilesets or [])
    gaps = list(known_gaps or [])
    admin_staged = (
        int(staged_only_count) if staged_admin_count is None
        else int(staged_admin_count)
    )

    if vt:
        tile_total = sum(int(t.get("tile_count") or 0) for t in vt)
        vt_state = "api_available" if tile_total > 0 else "published"
    else:
        tile_total = 0
        vt_state = "unavailable"
        gaps.append("No active vector tileset published.")

    rt_state = "api_available" if rt else "unavailable"

    if search and int(search.get("documents") or 0) > 0:
        search_state = "api_available"
    elif staged_only_count > 0:
        search_state = "exists"
        gaps.append("Staged source records exist but are not published to an active search generation.")
    else:
        search_state = "unavailable"
        gaps.append("No active search index generation.")

    if routing and int(routing.get("edge_count") or 0) > 0:
        routing_state = "incomplete"  # TIGER edges carry oneway=unknown / estimated speeds
        gaps.append("Road routing uses estimated speeds and undisclosed/unknown directionality where not asserted.")
    else:
        routing_state = "unavailable"
        gaps.append("No active road routing generation.")

    # Address coverage is unavailable unless published address entities exist.
    # Search-served address docs alone cannot upgrade a zero entity count
    # (unadmitted sources such as NAD must not be claimed as covered).
    if int(address_count) > 0:
        if int(address_search_doc_count) > 0:
            addr_state = "api_available"
        else:
            addr_state = "published"
    else:
        addr_state = "unavailable"
        gaps.append("No street-address points published in this stack.")

    if int(building_search_doc_count) > 0:
        building_state = "api_available"
    elif int(building_count) > 0:
        building_state = "published"
        gaps.append(
            "Building footprints are published but unnamed, so they are "
            "not searchable.")
    elif int(staged_building_count) > 0:
        building_state = "exists"
        gaps.append(
            "Building source records exist but are not published.")
    else:
        building_state = "unavailable"

    if int(admin_search_doc_count) > 0:
        admin_state = "api_available"
    elif int(admin_entity_count) > 0:
        admin_state = "published"
        gaps.append(
            "Administrative entities are published but not present in an "
            "active search generation.")
    elif admin_staged > 0:
        admin_state = "exists"
        gaps.append(
            "Administrative source records exist but are not published.")
    else:
        admin_state = "unavailable"
        gaps.append("No administrative boundaries published in this stack.")

    if published_dataset_count > 0 and independently_verified_datasets >= published_dataset_count:
        prov_state = "verified"
    elif published_dataset_count > 0:
        prov_state = "incomplete"
    else:
        prov_state = "unavailable"

    return {
        "states_vocabulary": list(COVERAGE_STATES),
        "dimensions": {
            "administrative": {
                "state": admin_state,
                "entity_count": int(admin_entity_count),
                "search_doc_count": int(admin_search_doc_count),
                "staged_count": int(admin_staged),
            },
            "search": {
                "state": search_state,
                "documents": int((search or {}).get("documents") or 0),
            },
            "streets_and_addresses": {
                "state": addr_state,
                "address_count": int(address_count),
                "search_doc_count": int(address_search_doc_count),
            },
            "buildings": {
                "state": building_state,
                "entity_count": int(building_count),
                "search_doc_count": int(building_search_doc_count),
                "staged_count": int(staged_building_count),
            },
            "roads_and_routing": {
                "state": routing_state,
                "edge_count": int((routing or {}).get("edge_count") or 0),
            },
            "vector_tiles": {
                "state": vt_state,
                "tileset_count": len(vt),
                "tile_count": tile_total,
            },
            "raster": {"state": rt_state, "tileset_count": len(rt)},
            "provenance": {
                "state": prov_state,
                "published_datasets": int(published_dataset_count),
                "independently_verified_datasets": int(independently_verified_datasets),
            },
        },
        "known_gaps": gaps,
    }


def _tile_sql(zoom: int) -> tuple[str, str]:
    n = 2 ** zoom
    x = f"floor((lon + 180.0) / 360.0 * {n})::int"
    y = (f"floor((1.0 - ln(tan(radians(lat)) + 1.0 / cos(radians(lat)))"
         f" / pi()) / 2.0 * {n})::int")
    return x, y


def _bin_points(conn, layer, dataset_id, snapshot, points_sql, params,
                base_zoom, filt):
    """points_sql must yield (lon, lat, cc) rows. Replaces any previous
    cells for (layer, dataset, snapshot) atomically."""
    if not (0 <= base_zoom <= 12):
        raise ValueError("base_zoom must be 0..12")
    xs, ys = _tile_sql(base_zoom)
    n = 2 ** base_zoom
    with conn.transaction():
        conn.execute(
            "DELETE FROM coverage_cells WHERE layer=%s AND dataset_id=%s"
            " AND snapshot_sha256=%s", (layer, dataset_id, snapshot))
        seen, non_point = conn.execute(
            f"SELECT count(*), count(*) FILTER (WHERE lon IS NULL OR"  # nosec B608  # noqa: S608 — internal fragments; values bound via %s
            f" lat IS NULL) FROM ({points_sql}) q", params).fetchone()
        conn.execute(
            f"INSERT INTO coverage_cells (layer, dataset_id,"  # nosec B608  # noqa: S608 — xs/ys/n derived from validated int zoom
            f" snapshot_sha256, zoom, x, y, country_code, feature_count)"
            f" SELECT %s, %s, %s, %s, LEAST({n - 1}, GREATEST(0, tx)),"
            f" LEAST({n - 1}, GREATEST(0, ty)), COALESCE(cc,''), count(*)"
            f" FROM (SELECT {xs} AS tx, {ys} AS ty, cc FROM"
            f"        ({points_sql}) p"
            f"        WHERE lat BETWEEN -{MAX_LAT} AND {MAX_LAT}"
            f"          AND lon BETWEEN -180 AND 180) t"
            f" GROUP BY 5, 6, 7",
            (layer, dataset_id, snapshot, base_zoom, *params))
        binned, = conn.execute(
            "SELECT COALESCE(sum(feature_count),0) FROM coverage_cells"
            " WHERE layer=%s AND dataset_id=%s AND snapshot_sha256=%s"
            " AND zoom=%s", (layer, dataset_id, snapshot, base_zoom)
        ).fetchone()
        cells, = conn.execute(
            "SELECT count(DISTINCT (x, y)) FROM coverage_cells WHERE"
            " layer=%s AND dataset_id=%s AND snapshot_sha256=%s AND zoom=%s",
            (layer, dataset_id, snapshot, base_zoom)).fetchone()
        # derive coarser zooms by summation
        for z in range(base_zoom - 1, -1, -1):
            conn.execute(
                "INSERT INTO coverage_cells (layer, dataset_id,"
                " snapshot_sha256, zoom, x, y, country_code, feature_count)"
                " SELECT layer, dataset_id, snapshot_sha256, %s, x / 2,"
                " y / 2, country_code, sum(feature_count) FROM"
                " coverage_cells WHERE layer=%s AND dataset_id=%s AND"
                " snapshot_sha256=%s AND zoom=%s GROUP BY 1,2,3,5,6,7",
                (z, layer, dataset_id, snapshot, z + 1))
        import json
        conn.execute(
            "INSERT INTO coverage_builds (layer, dataset_id,"
            " snapshot_sha256, base_zoom, filter, features_seen,"
            " features_binned, features_out_of_range, cells_at_base)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (layer, dataset_id, snapshot, base_zoom, json.dumps({**filt, "features_non_point": non_point}),
             seen, int(binned), seen - int(binned) - non_point, cells))
    conn.commit()
    return {"layer": layer, "dataset_id": dataset_id,
            "snapshot": snapshot, "base_zoom": base_zoom,
            "features_seen": seen, "features_binned": int(binned),
            # |lat| > 85.0511 or |lon| > 180 — NOT non-point geometry
            "features_out_of_range": seen - int(binned) - non_point,
            # polygons/lines have no ST_X/ST_Y: unsupported here, counted
            # separately rather than reported as out-of-range points
            "features_non_point": non_point,
            "cells_at_base": cells}


def build_staged(conn, *, dataset_id: str, snapshot_sha256: str,
                 adapter: str = "geonames",
                 feature_classes: list[str] | None = None,
                 base_zoom: int = BASE_ZOOM) -> dict:
    """Index bulk-staged source points (optionally only the feature
    classes eligible for promotion, e.g. ['P','A'])."""
    # ST_X/ST_Y RAISE on non-point geometry: guard with GeometryType so a
    # polygon/line source yields NULL lon/lat (counted as non-point)
    sql = ("SELECT CASE WHEN GeometryType(g)='POINT' THEN ST_X(g) END AS lon,"
           " CASE WHEN GeometryType(g)='POINT' THEN ST_Y(g) END AS lat,"
           " cc FROM ("
           " SELECT ST_GeomFromWKB(geometry_wkb, 4326) AS g,"
           "        attributes->>'country_code' AS cc"
           "   FROM source_records WHERE dataset_id=%s AND"
           "        snapshot_sha256=%s AND adapter=%s AND"
           "        geometry_wkb IS NOT NULL"
           "        AND (%s::text[] IS NULL OR"
           "             attributes->>'feature_class' = ANY(%s))) s")
    fc = [c.upper() for c in feature_classes] if feature_classes else None
    return _bin_points(conn, "staged", dataset_id, snapshot_sha256, sql,
                       (dataset_id, snapshot_sha256, adapter, fc, fc),
                       base_zoom, {"adapter": adapter,
                                   "feature_classes": fc})


def parse_points_file(text: str) -> list[tuple[float, float, str]]:
    """Parse NDJSON ``{lon,lat,cc}`` or CSV ``lon,lat[,cc]`` lines."""
    import json as _json
    pts: list[tuple[float, float, str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("{"):
            o = _json.loads(line)
            pts.append((float(o["lon"]), float(o["lat"]),
                        str(o.get("cc") or o.get("country_code") or "")))
        else:
            parts = [p.strip() for p in line.split(",")]
            pts.append((float(parts[0]), float(parts[1]),
                        parts[2] if len(parts) > 2 else ""))
    return pts


def append_points(conn, *, layer: str, dataset_id: str, snapshot_sha256: str,
                  points: list[tuple[float, float, str]],
                  base_zoom: int = BASE_ZOOM) -> dict:
    """Incrementally upsert ``(lon, lat, country_code)`` into an existing
    coverage snapshot at ``base_zoom``, then rebuild coarser zooms.

    Requires a prior ``_bin_points`` / ``build_*`` for the same
    ``(layer, dataset_id, snapshot)``. Does not invent coverage for a
    missing snapshot — callers must full-build first.
    """
    if not (0 <= base_zoom <= 12):
        raise ValueError("base_zoom must be 0..12")
    if not points:
        return {"layer": layer, "dataset_id": dataset_id,
                "snapshot": snapshot_sha256, "appended": 0,
                "out_of_range": 0, "cells_touched": 0}
    exists = conn.execute(
        "SELECT 1 FROM coverage_builds WHERE layer=%s AND dataset_id=%s"
        " AND snapshot_sha256=%s LIMIT 1",
        (layer, dataset_id, snapshot_sha256)).fetchone()
    if not exists:
        raise ValueError(
            "no coverage_builds row for this layer/dataset/snapshot — "
            "run a full build before append_points")
    n = 2 ** base_zoom
    appended = 0
    oor = 0
    touched: set[tuple[int, int, str]] = set()
    import json
    import math
    from collections import Counter
    prev = conn.execute(
        "SELECT features_seen, features_binned, features_out_of_range"
        " FROM coverage_builds WHERE layer=%s AND dataset_id=%s"
        " AND snapshot_sha256=%s ORDER BY build_id DESC LIMIT 1",
        (layer, dataset_id, snapshot_sha256)).fetchone()
    # Aggregate in-process so N points touching the same cell become one upsert.
    cell_delta: Counter[tuple[int, int, str]] = Counter()
    for lon, lat, cc in points:
        if lon is None or lat is None:
            continue
        if not (-180 <= lon <= 180 and -MAX_LAT <= lat <= MAX_LAT):
            oor += 1
            continue
        z = n
        tx = int(min(z - 1, max(0, math.floor((lon + 180.0) / 360.0 * z))))
        r = math.radians(lat)
        ty = int(min(z - 1, max(0, math.floor(
            (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi)
            / 2.0 * z))))
        cc_s = cc or ""
        cell_delta[(tx, ty, cc_s)] += 1
        appended += 1
    with conn.transaction():
        if cell_delta:
            for (tx, ty, cc_s), cnt in cell_delta.items():
                conn.execute(
                    "INSERT INTO coverage_cells (layer, dataset_id,"
                    " snapshot_sha256, zoom, x, y, country_code, feature_count)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
                    " ON CONFLICT (layer, dataset_id, snapshot_sha256, zoom, x, y,"
                    " country_code) DO UPDATE SET"
                    " feature_count = coverage_cells.feature_count"
                    " + EXCLUDED.feature_count",
                    (layer, dataset_id, snapshot_sha256, base_zoom, tx, ty,
                     cc_s, cnt))
                touched.add((tx, ty, cc_s))
            # Rebuild coarser zooms from the updated base.
            conn.execute(
                "DELETE FROM coverage_cells WHERE layer=%s AND dataset_id=%s"
                " AND snapshot_sha256=%s AND zoom < %s",
                (layer, dataset_id, snapshot_sha256, base_zoom))
            for z in range(base_zoom - 1, -1, -1):
                conn.execute(
                    "INSERT INTO coverage_cells (layer, dataset_id,"
                    " snapshot_sha256, zoom, x, y, country_code, feature_count)"
                    " SELECT layer, dataset_id, snapshot_sha256, %s, x / 2,"
                    " y / 2, country_code, sum(feature_count) FROM"
                    " coverage_cells WHERE layer=%s AND dataset_id=%s AND"
                    " snapshot_sha256=%s AND zoom=%s GROUP BY 1,2,3,5,6,7",
                    (z, layer, dataset_id, snapshot_sha256, z + 1))
        cells, = conn.execute(
            "SELECT count(DISTINCT (x, y)) FROM coverage_cells WHERE"
            " layer=%s AND dataset_id=%s AND snapshot_sha256=%s AND zoom=%s",
            (layer, dataset_id, snapshot_sha256, base_zoom)).fetchone()
        conn.execute(
            "INSERT INTO coverage_builds (layer, dataset_id,"
            " snapshot_sha256, base_zoom, filter, features_seen,"
            " features_binned, features_out_of_range, cells_at_base)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (layer, dataset_id, snapshot_sha256, base_zoom,
             json.dumps({"append": True, "appended": appended,
                         "out_of_range": oor}),
             int(prev[0]) + appended + oor,
             int(prev[1]) + appended,
             int(prev[2]) + oor,
             int(cells)))
    conn.commit()
    return {"layer": layer, "dataset_id": dataset_id,
            "snapshot": snapshot_sha256, "appended": appended,
            "out_of_range": oor, "cells_touched": len(touched)}


def build_search_layers(conn, *, base_zoom: int = BASE_ZOOM) -> list[dict]:
    """(Re)index every ACTIVE search generation as layer search:<scope>.
    Layers of generations that are no longer active are removed so the
    index always reflects what is served now."""
    out = []
    gens = conn.execute(
        "SELECT generation_id::text, scope FROM search_index_generations"
        " WHERE status='active' ORDER BY scope").fetchall()
    active_keys = {(f"search:{s}", g) for g, s in gens}
    for layer, snap in conn.execute(
            "SELECT DISTINCT layer, snapshot_sha256 FROM coverage_cells"
            " WHERE layer LIKE 'search:%'").fetchall():
        if (layer, snap) not in active_keys:
            conn.execute(
                "DELETE FROM coverage_cells WHERE layer=%s AND"
                " snapshot_sha256=%s", (layer, snap))
    conn.commit()
    for gid, scope in gens:
        sql = ("SELECT ST_X(point) AS lon, ST_Y(point) AS lat,"
               " country_code AS cc FROM search_documents"
               " WHERE generation_id=%s::uuid AND point IS NOT NULL")
        out.append(_bin_points(conn, f"search:{scope}", "search", gid, sql,
                               (gid,), base_zoom, {"scope": scope}))
    return out


# ------------------------------------------------------------- queries

_SERVED = ("(layer LIKE 'search:%%' AND (layer, snapshot_sha256) IN ("
           " SELECT 'search:' || scope, generation_id::text FROM"
           " search_index_generations WHERE status='active'))")


def _bbox_cells_clause(bbox, zoom):
    if bbox is None:
        return "", ()
    w, s, e, n = [float(v) for v in bbox]
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("invalid bbox")
    z = 2 ** zoom
    import math

    def tx(lon):
        return int(min(z - 1, max(0, math.floor((lon + 180) / 360 * z))))

    def ty(lat):
        lat = max(-MAX_LAT, min(MAX_LAT, lat))
        r = math.radians(lat)
        return int(min(z - 1, max(0, math.floor(
            (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi)
            / 2 * z))))
    return (" AND x BETWEEN %s AND %s AND y BETWEEN %s AND %s",
            (tx(w), tx(e), ty(n), ty(s)))


def cell_grid(conn, zoom: int = 4, bbox=None) -> dict:
    """Per-cell staged vs served counts (the explorer data source)."""
    if not (0 <= zoom <= BASE_ZOOM):
        raise ValueError(f"zoom must be 0..{BASE_ZOOM}")
    clause, cp = _bbox_cells_clause(bbox, zoom)
    rows = conn.execute(
        "SELECT x, y, sum(feature_count) FILTER (WHERE layer='staged'),"  # nosec B608  # noqa: S608 — _SERVED/clause internal literals; values bound via %s
        " sum(feature_count) FILTER (WHERE " + _SERVED + "),"
        " (array_agg(country_code ORDER BY feature_count DESC)"
        "  FILTER (WHERE country_code<>''))[1]"
        " FROM coverage_cells WHERE zoom=%s" + clause +
        " AND (layer='staged' OR " + _SERVED + ")"
        " GROUP BY x, y ORDER BY x, y", (zoom, *cp)).fetchall()
    cells = [{"x": r[0], "y": r[1], "staged": int(r[2] or 0),
              "served": int(r[3] or 0), "country": r[4]} for r in rows]
    return {"zoom": zoom, "cells": cells,
            "summary": {
                "cells": len(cells),
                "served_cells": sum(1 for c in cells if c["served"] > 0),
                "unserved_cells": sum(1 for c in cells
                                      if c["staged"] > 0
                                      and c["served"] == 0),
                "staged_features": sum(c["staged"] for c in cells),
                "served_features": sum(c["served"] for c in cells)}}


def attribution(conn, zoom: int = 6, limit: int = 50) -> dict:
    """Per-country gap attribution: staged vs served features, unserved
    cells, and a ranked 'promote next' list. A feature counts as served
    when the active search generations index a point in the same
    (cell, country); this is a measured spatial join, not a bbox test.

    ``served_features`` is the indexed count, not ``min(staged, served)``.
    A cell whose index is larger than its staged layer stays visible.
    ``unserved_features`` is the sum of ``max(0, staged - served)`` per
    cell, so one over-served cell does not cancel a gap in another.
    """
    if not (0 <= zoom <= BASE_ZOOM):
        raise ValueError(f"zoom must be 0..{BASE_ZOOM}")
    rows = conn.execute(
        "WITH c AS (SELECT x, y, country_code,"  # nosec B608  # noqa: S608 — _SERVED internal literal; values bound via %s
        "  COALESCE(sum(feature_count) FILTER (WHERE layer='staged'),0) st,"
        "  COALESCE(sum(feature_count) FILTER (WHERE " + _SERVED +
        "),0) sv FROM coverage_cells WHERE zoom=%s"  # nosec B608 — _SERVED internal literal; values bound via %s
        "  AND (layer='staged' OR " + _SERVED + ")"  # nosec B608 — _SERVED internal literal; values bound via %s
        "  GROUP BY x, y, country_code)"
        " SELECT country_code, sum(st), sum(sv),"
        "  sum(GREATEST(st - sv, 0)),"
        "  count(*) FILTER (WHERE st>0), count(*) FILTER (WHERE st>0 AND"
        "  sv=0) FROM c WHERE country_code<>'' GROUP BY 1"
        " HAVING sum(st) > 0 ORDER BY sum(GREATEST(st - sv, 0)) DESC,"
        " 1 LIMIT %s", (zoom, limit)).fetchall()
    countries = [{
        "country": r[0], "staged_features": int(r[1]),
        "served_features": int(r[2]),
        "unserved_features": int(r[3]),
        "served_ratio": round(int(r[2]) / int(r[1]), 4),
        "staged_cells": int(r[4]), "unserved_cells": int(r[5])}
        for r in rows]
    tot = conn.execute(
        "SELECT COALESCE(sum(features_binned),0) FROM coverage_builds b"
        " WHERE layer='staged' AND build_id = (SELECT max(build_id) FROM"
        " coverage_builds WHERE layer='staged')").fetchone()[0]
    return {"zoom": zoom, "countries": countries,
            "promote_next": [c["country"] for c in countries
                             if c["unserved_features"] > 0][:10],
            "staged_features_indexed": int(tot)}


def status(conn) -> dict:
    return {"builds": [dict(zip(
        ("layer", "dataset_id", "snapshot", "base_zoom", "features_seen",
         "features_binned", "features_out_of_range", "cells_at_base",
         "built_at"), (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7],
                       r[8].isoformat()), strict=False))
        for r in conn.execute(
            "SELECT DISTINCT ON (layer, dataset_id, snapshot_sha256)"
            " layer, dataset_id, snapshot_sha256, base_zoom, features_seen,"
            " features_binned, features_out_of_range, cells_at_base,"
            " built_at FROM coverage_builds ORDER BY layer, dataset_id,"
            " snapshot_sha256, built_at DESC").fetchall()]}
