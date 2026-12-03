"""RoutingService — request-level facade over RoutingGraph (GEO-0008).

Owns: active-generation lookup, per-generation graph cache, endpoint
snapping (PostGIS nearest-edge + line-locate fraction), route assembly
into GeoJSON + distance/duration, matrix/isochrone/map-match services.
"""
from __future__ import annotations

import json
import math
import threading

from . import costing, engine, network

MAX_SNAP_M = 2_000.0          # refuse snaps beyond 2 km
MAX_MATRIX_CELLS = 400        # e.g. 20x20
MAX_TRACE_POINTS = 200
ISOCHRONE_MAX_COST_S = 4 * 3600.0

_graph_cache: dict[str, engine.RoutingGraph] = {}
_cache_lock = threading.Lock()


def _gen(conn, generation_id=None):
    if generation_id:
        return generation_id
    row = conn.execute(
        "SELECT generation_id FROM routing_graph_generations"
        " WHERE status='active'").fetchone()
    return str(row[0]) if row else None


def graph_for(conn, generation_id: str, profile: str,
              objective: str = "fastest") -> engine.RoutingGraph:
    key = f"{generation_id}:{profile}:{objective}"
    g = _graph_cache.get(key)
    if g is None:
        with _cache_lock:
            g = _graph_cache.get(key)
            if g is None:
                g = engine.RoutingGraph.load(conn, generation_id,
                                             profile, objective)
                _graph_cache[key] = g
    return g


def invalidate_cache(generation_id: str | None = None):
    with _cache_lock:
        if generation_id is None:
            _graph_cache.clear()
        else:
            for k in [k for k in _graph_cache if k.startswith(generation_id)]:
                _graph_cache.pop(k, None)


# ------------------------------------------------------------ snapping

def snap_edge(conn, generation_id: str, lon: float, lat: float,
              max_m: float = MAX_SNAP_M) -> dict | None:
    """Nearest routable edge within max_m. Returns edge_id, snapped
    point, fraction along canonical geometry, distance."""
    row = conn.execute(
        "SELECT edge_id, ST_AsGeoJSON(ST_ClosestPoint(geom,"
        " ST_SetSRID(ST_MakePoint(%s,%s),4326)))::json->>'coordinates' pt,"
        " ST_LineLocatePoint(geom, ST_SetSRID(ST_MakePoint(%s,%s),4326))"
        " frac,"
        " ST_Distance(geom::geography,"
        "  ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography) dist"
        " FROM routing_edges"
        " WHERE generation_id=%s"
        "  AND ST_DWithin(geom::geography,"
        "   ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography, %s)"
        " ORDER BY dist LIMIT 1",
        (lon, lat, lon, lat, lon, lat, generation_id,
         lon, lat, max_m)).fetchone()
    if not row:
        return None
    pt = json.loads(row[1])
    return {"edge_id": row[0], "point": (pt[0], pt[1]),
            "fraction": float(row[2]), "distance_m": float(row[3])}


def _edge_index(g: engine.RoutingGraph) -> dict[int, int]:
    return {e["edge_id"]: i for i, e in enumerate(g.edges)}


# ------------------------------------------------------- geometry utils

def _sub_coords(coords, f0, f1):
    """Coords of the sub-path between canonical fractions f0..f1
    (f0<f1), interpolating endpoints."""
    n = len(coords)
    if n < 2:
        return coords
    cum = [0.0]
    for i in range(1, n):
        cum.append(cum[-1] + network._hav_m(coords[i - 1], coords[i]))
    total = cum[-1] or 1.0
    targets = [cum[i] / total for i in range(n)]

    def interp(f):
        if f <= 0:
            return coords[0]
        if f >= 1:
            return coords[-1]
        for i in range(1, n):
            if targets[i] >= f:
                t = (f - targets[i - 1]) / (targets[i] - targets[i - 1]
                                            or 1e-12)
                return (coords[i - 1][0] + t * (coords[i][0]
                                                - coords[i - 1][0]),
                        coords[i - 1][1] + t * (coords[i][1]
                                                - coords[i - 1][1]))
        return coords[-1]

    lo, hi = min(f0, f1), max(f0, f1)
    pts = [interp(lo)]
    for i in range(n):
        if lo < targets[i] < hi:
            pts.append(coords[i])
    pts.append(interp(hi))
    return pts


def segment_coords(g: engine.RoutingGraph, seg: dict) -> list:
    e = g.edges[seg["edge_index"]]
    coords = e["coords"] if seg["dir"] == "f" else list(reversed(e["coords"]))
    # f0/f1 are canonical fractions along from->to; for 'b' travel the
    # canonical fraction decreases, so canonical lo/hi is what matters
    return _sub_coords(e["coords"], min(seg["f0"], seg["f1"]),
                       max(seg["f0"], seg["f1"])) \
        if seg["dir"] == "f" else \
        list(reversed(_sub_coords(e["coords"], min(seg["f0"], seg["f1"]),
                                  max(seg["f0"], seg["f1"]))))


def assemble_route(g: engine.RoutingGraph, path: dict) -> dict:
    """path = engine.route() result -> geometry, distance, duration."""
    coords_all: list = []
    distance_m = 0.0
    duration_s = 0.0
    edge_refs = []
    for seg in path["segments"]:
        e = g.edges[seg["edge_index"]]
        sub = segment_coords(g, seg)
        if coords_all and sub and coords_all[-1] == sub[0]:
            coords_all.extend(sub[1:])
        else:
            coords_all.extend(sub)
        span = abs(seg["f1"] - seg["f0"])
        edge_refs.append({"edge_id": e["edge_id"],
                          "name": e["name"], "road_class": e["road_class"],
                          "length_m": round(e["length_m"] * span, 1)})
        distance_m += e["length_m"] * span
        speed = costing.edge_speed_kmh(g.profile, e["road_class"],
                                       e["maxspeed_kmh"])
        duration_s += (e["length_m"] * span) / (speed / 3.6)
    # turn penalties: one per node transition between segments
    n_transitions = max(0, len(path["segments"]) - 1)
    duration_s += n_transitions * costing.turn_penalty_s(g.profile)
    return {"geometry": {"type": "LineString", "coordinates": coords_all},
            "distance_m": round(distance_m, 1),
            "duration_s": round(duration_s, 1),
            "edge_refs": edge_refs}


# ------------------------------------------------------------- service

class RoutingService:
    def __init__(self, conn, actor: str = "meridian/routing"):
        self.conn = conn
        self.actor = actor

    # -- route ---------------------------------------------------------
    def route(self, coordinates: list, profile: str = "car",
              objective: str = "fastest", generation_id=None,
              alternatives: int = 0) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph",
                    "message": "no active routing graph generation"}
        if profile not in costing.PROFILES:
            return {"error": "unsupported_profile",
                    "message": f"profile must be one of "
                               f"{sorted(costing.PROFILES)}"}
        if objective not in ("fastest", "shortest"):
            return {"error": "unsupported_objective"}
        if not (2 <= len(coordinates) <= 25):
            return {"error": "waypoint_count",
                    "message": "2..25 waypoints required"}
        g = graph_for(self.conn, gid, profile, objective)
        eidx = _edge_index(g)

        snaps = []
        for c in coordinates:
            lon, lat = c[0], c[1]
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                return {"error": "invalid_coordinate",
                        "message": f"coordinate out of range: {c}"}
            s = snap_edge(self.conn, gid, lon, lat)
            if s is None:
                return {"error": "no_nearby_network",
                        "message": f"no routable edge within "
                                   f"{MAX_SNAP_M:.0f} m of {c}"}
            ei = eidx.get(s["edge_id"])
            if ei is None:
                return {"error": "edge_not_in_profile",
                        "message": "nearest edge is not traversable "
                                   "by this profile"}
            snaps.append({"edge_index": ei, "fraction": s["fraction"],
                          "point": s["point"], "snap_m": s["distance_m"],
                          "edge_id": s["edge_id"]})

        legs = []
        total_d = total_t = 0.0
        warnings = ["speeds are road-class estimates, not measurements",
                    "access restrictions may be incomplete — source "
                    "lacks access tags"]
        if alternatives:
            warnings.append("alternative routes not implemented in "
                            "engine v1 — single best route returned")
        for a, b in zip(snaps, snaps[1:]):
            path = g.route(a, b)
            if path is None:
                return {"error": "no_route",
                        "message": "no path between waypoints "
                                   f"({a['point']} -> {b['point']})"}
            if "error" in path:
                return {"error": path["error"],
                        "message": "route search limit exceeded"}
            asm = assemble_route(g, path)
            legs.append({"geometry": asm["geometry"],
                         "distance_m": asm["distance_m"],
                         "duration_s": asm["duration_s"],
                         "edge_refs": asm["edge_refs"],
                         "maneuvers": navigate_maneuvers(g, path)})
            total_d += asm["distance_m"]
            total_t += asm["duration_s"]
        return {
            "generation_id": gid, "profile": profile,
            "objective": objective,
            "costing_version": costing.COSTING_VERSION,
            "distance_m": round(total_d, 1),
            "duration_s": round(total_t, 1),
            "legs": legs,
            "waypoints": [{"position": list(s["point"]),
                           "snap_distance_m": round(s["snap_m"], 1),
                           "edge_id": s["edge_id"]} for s in snaps],
            "warnings": warnings,
        }

    # -- matrix ---------------------------------------------------------
    def matrix(self, sources: list, targets: list, profile: str = "car",
               generation_id=None) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        if len(sources) * len(targets) > MAX_MATRIX_CELLS:
            return {"error": "matrix_too_large",
                    "message": f"max {MAX_MATRIX_CELLS} cells"}
        g = graph_for(self.conn, gid, profile, "fastest")
        eidx = _edge_index(g)

        def to_node(c):
            s = snap_edge(self.conn, gid, c[0], c[1])
            if s is None:
                return None
            ei = eidx.get(s["edge_id"])
            if ei is None:
                return None
            e = g.edges[ei]
            # approximate: snap node = nearer endpoint
            return e["from_node"] if s["fraction"] < 0.5 else e["to_node"]

        src_nodes = [to_node(c) for c in sources]
        tgt_nodes = [to_node(c) for c in targets]
        if any(n is None for n in src_nodes + tgt_nodes):
            return {"error": "no_nearby_network"}
        dists = g.distances_to(src_nodes)
        # distance in metres via the shortest-objective graph (cost=length)
        g_short = graph_for(self.conn, gid, profile, "shortest")
        # map shortest-graph node ids are identical (same generation)
        dshort = g_short.distances_to(src_nodes)
        cells = []
        for i, sn in enumerate(src_nodes):
            row = []
            dd = dists[sn]
            ds = dshort[sn]
            for tn in tgt_nodes:
                if sn == tn:
                    row.append({"duration_s": 0.0, "distance_m": 0.0,
                                "reachable": True})
                elif tn in dd:
                    row.append({"duration_s": round(dd[tn], 1),
                                "distance_m": round(ds.get(tn), 1)
                                if tn in ds else None,
                                "reachable": True})
                else:
                    row.append({"duration_s": None, "distance_m": None,
                                "reachable": False})
            cells.append(row)
        return {"generation_id": gid, "profile": profile,
                "units": {"duration": "seconds", "distance": "metres"},
                "matrix": cells}

    # -- nearest ---------------------------------------------------------
    def nearest(self, lon: float, lat: float, generation_id=None,
                max_m: float = MAX_SNAP_M, limit: int = 5) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        rows = self.conn.execute(
            "SELECT edge_id, name, road_class, licence_domain,"
            " ST_AsGeoJSON(ST_ClosestPoint(geom,"
            "  ST_SetSRID(ST_MakePoint(%s,%s),4326)))::json->>'coordinates'"
            " pt,"
            " ST_Distance(geom::geography,"
            "  ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography) dist"
            " FROM routing_edges WHERE generation_id=%s"
            "  AND ST_DWithin(geom::geography,"
            "   ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography, %s)"
            " ORDER BY dist LIMIT %s",
            (lon, lat, lon, lat, gid, lon, lat, max_m, limit)).fetchall()
        return {"generation_id": gid, "query": [lon, lat],
                "results": [
                    {"edge_id": r[0], "name": r[1], "road_class": r[2],
                     "licence_domain": r[3],
                     "snapped": json.loads(r[4]),
                     "distance_m": round(float(r[5]), 1)}
                    for r in rows]}

    # -- isochrone --------------------------------------------------------
    def isochrone(self, lon: float, lat: float, profile: str = "car",
                  cost_s: float = 900.0, generation_id=None) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        if not (0 < cost_s <= ISOCHRONE_MAX_COST_S):
            return {"error": "cost_out_of_range"}
        g = graph_for(self.conn, gid, profile, "fastest")
        eidx = _edge_index(g)
        s = snap_edge(self.conn, gid, lon, lat)
        if s is None:
            return {"error": "no_nearby_network"}
        ei = eidx.get(s["edge_id"])
        if ei is None:
            return {"error": "edge_not_in_profile"}
        e = g.edges[ei]
        node = e["from_node"] if s["fraction"] < 0.5 else e["to_node"]
        dist = g.dijkstra(node, max_cost=cost_s)
        # collect reached edges: edge reachable if either endpoint in dist
        reached = []
        total_edges = 0
        for edge in g.edges:
            c1 = dist.get(edge["from_node"])
            c2 = dist.get(edge["to_node"])
            if c1 is None and c2 is None:
                continue
            total_edges += 1
            reached.append({"type": "Feature",
                            "geometry": {"type": "LineString",
                                         "coordinates": edge["coords"]},
                            "properties": {"edge_id": edge["edge_id"],
                                           "name": edge["name"],
                                           "cost_s": round(
                                               min(x for x in (c1, c2)
                                                   if x is not None), 1)}})
        return {"generation_id": gid, "profile": profile,
                "origin": [lon, lat], "cost_s": cost_s,
                "reached_nodes": len(dist), "reached_edges": total_edges,
                "features": reached}

    # -- map match ---------------------------------------------------------
    def map_match(self, points: list, profile: str = "car",
                  generation_id=None, radius_m: float = 60.0) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        if not (2 <= len(points) <= MAX_TRACE_POINTS):
            return {"error": "trace_size",
                    "message": f"2..{MAX_TRACE_POINTS} points"}
        g = graph_for(self.conn, gid, profile, "fastest")
        eidx = _edge_index(g)
        matched = []
        unmatched = []
        prev = None
        for pt in points:
            if isinstance(pt, dict):
                lon, lat = float(pt["lon"]), float(pt["lat"])
            else:
                lon, lat = float(pt[0]), float(pt[1])
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                unmatched.append({"point": [lon, lat],
                                  "reason": "invalid_coordinate"})
                matched.append(None)
                continue
            cands = self.conn.execute(
                "SELECT edge_id,"
                " ST_AsGeoJSON(ST_ClosestPoint(geom,"
                "  ST_SetSRID(ST_MakePoint(%s,%s),4326)))::json->>'coordinates'"
                " pt,"
                " ST_LineLocatePoint(geom,"
                "  ST_SetSRID(ST_MakePoint(%s,%s),4326)) frac,"
                " ST_Distance(geom::geography,"
                "  ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography) d"
                " FROM routing_edges WHERE generation_id=%s"
                "  AND ST_DWithin(geom::geography,"
                "   ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography,%s)"
                " ORDER BY d LIMIT 3",
                (lon, lat, lon, lat, lon, lat, gid, lon, lat,
                 radius_m)).fetchall()
            cands = [c for c in cands if eidx.get(c[0]) is not None]
            if not cands:
                unmatched.append({"point": [lon, lat]})
                matched.append(None)
                continue
            # greedy: nearest candidate; if previous match exists prefer
            # candidate whose edge connects cheaply — v1: nearest wins,
            # confidence recorded honestly
            best = min(cands, key=lambda c: float(c[3]))
            ptj = json.loads(best[1])
            matched.append({"edge_id": best[0],
                            "edge_index": eidx[best[0]],
                            "point": ptj,
                            "fraction": float(best[2]),
                            "distance_m": round(float(best[3]), 1)})
        # stitch matched edge geometry in order
        coords = []
        for m in matched:
            if m is None:
                continue
            e = g.edges[m["edge_index"]]
            sub = segment_coords(g, {"edge_index": m["edge_index"],
                                     "dir": "f", "f0": 0.0, "f1": 1.0})
            if coords and sub and coords[-1] == sub[0]:
                coords.extend(sub[1:])
            else:
                coords.extend(sub)
        quality = ("good" if not unmatched and all(
            m and m["distance_m"] <= radius_m / 2 for m in matched)
            else "degraded" if matched else "poor")
        return {"generation_id": gid, "profile": profile,
                "points": len(points), "matched": sum(
                    1 for m in matched if m),
                "unmatched": unmatched, "quality": quality,
                "geometry": {"type": "LineString", "coordinates": coords}}


# maneuver generation lives in navigate.py; imported lazily to avoid
# circulars at module import time in tests.
def navigate_maneuvers(g, path):
    from . import navigate
    return navigate.maneuvers(g, path)
