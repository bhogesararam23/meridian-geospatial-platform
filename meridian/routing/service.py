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
# map-match HMM: candidate count per point, trace length cap for the
# sequence decoder (longer traces use documented greedy fallback),
# and score weights — emission in metres, transition is the
# |network_distance - great_circle_distance| discrepancy in metres.
HMM_CANDIDATES = 4
HMM_MAX_POINTS = 50
HMM_EMISSION_W = 1.0
HMM_TRANSITION_W = 1.0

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
              objective: str = "fastest", *,
              strict_direction: bool = False) -> engine.RoutingGraph:
    strict = bool(strict_direction)
    key = f"{generation_id}:{profile}:{objective}:strict={int(strict)}"
    g = _graph_cache.get(key)
    if g is None:
        with _cache_lock:
            g = _graph_cache.get(key)
            if g is None:
                g = engine.RoutingGraph.load(
                    conn, generation_id, profile, objective,
                    strict_direction=strict)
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
    e["coords"] if seg["dir"] == "f" else list(reversed(e["coords"]))
    # f0/f1 are canonical fractions along from->to; for 'b' travel the
    # canonical fraction decreases, so canonical lo/hi is what matters
    return _sub_coords(e["coords"], min(seg["f0"], seg["f1"]),
                       max(seg["f0"], seg["f1"])) \
        if seg["dir"] == "f" else \
        list(reversed(_sub_coords(e["coords"], min(seg["f0"], seg["f1"]),
                                  max(seg["f0"], seg["f1"]))))


def assemble_route(g: engine.RoutingGraph, path: dict) -> dict:
    """path = engine.route() result -> geometry, distance, duration."""
    from .directionality import normalize_oneway
    coords_all: list = []
    distance_m = 0.0
    duration_s = 0.0
    unknown_m = 0.0
    edge_refs = []
    for seg in path["segments"]:
        e = g.edges[seg["edge_index"]]
        sub = segment_coords(g, seg)
        if coords_all and sub and coords_all[-1] == sub[0]:
            coords_all.extend(sub[1:])
        else:
            coords_all.extend(sub)
        span = abs(seg["f1"] - seg["f0"])
        seg_m = e["length_m"] * span
        ow = normalize_oneway(e.get("oneway", "unknown"))
        edge_refs.append({"edge_id": e["edge_id"],
                          "name": e["name"], "road_class": e["road_class"],
                          "length_m": round(seg_m, 1),
                          "oneway": ow})
        if ow == "unknown":
            unknown_m += seg_m
        distance_m += seg_m
        speed = costing.edge_speed_kmh(g.profile, e["road_class"],
                                       e["maxspeed_kmh"])
        duration_s += seg_m / (speed / 3.6)
    # turn penalties: one per node transition between segments
    n_transitions = max(0, len(path["segments"]) - 1)
    duration_s += n_transitions * costing.turn_penalty_s(g.profile)
    return {"geometry": {"type": "LineString", "coordinates": coords_all},
            "distance_m": round(distance_m, 1),
            "duration_s": round(duration_s, 1),
            "edge_refs": edge_refs,
            "unknown_direction_m": round(unknown_m, 1)}


def exploratory_assumptions(
        g: engine.RoutingGraph, *,
        unknown_direction_m: float | None = None,
        total_distance_m: float | None = None) -> dict:
    """Machine-readable routing assumptions (#46).

    Always includes estimated-speeds / incomplete-access. When the graph
    (or this path) uses unknown-direction edges, adds the exploratory
    both-ways assumption and optional length share.
    """
    assumptions: list[dict[str, object]] = [
        {"code": "estimated_speeds",
         "detail": "speeds are road-class estimates, not measurements"},
        {"code": "incomplete_access",
         "detail": "access restrictions may be incomplete — source "
                   "lacks access tags"},
    ]
    share = None
    if (total_distance_m is not None and total_distance_m > 0
            and unknown_direction_m is not None):
        share = round(float(unknown_direction_m) / float(total_distance_m), 4)
    uses_unknown = bool(getattr(g, "direction_unknown", False)) or (
        share is not None and share > 0)
    if uses_unknown and not getattr(g, "strict_direction", False):
        assumptions.append({
            "code": "unknown_direction_both_ways",
            "detail": "road direction is unknown in the source — both "
                      "directions were routed under an exploratory "
                      "assumption, not verified two-way travel",
            "unknown_direction_share": share,
        })
    out: dict[str, object] = {
        "assumptions": assumptions,
        "routing_quality": "exploratory",
    }
    if share is not None:
        out["unknown_direction_share"] = share
    elif uses_unknown:
        out["unknown_direction_share"] = None  # graph-level; no path length
    return out


def build_leg(g, path: dict) -> dict:
    asm = assemble_route(g, path)
    return {"geometry": asm["geometry"], "distance_m": asm["distance_m"],
            "duration_s": asm["duration_s"], "edge_refs": asm["edge_refs"],
            "maneuvers": navigate_maneuvers(g, path)}


def alternatives_for(g, snaps: list, n: int) -> tuple[list, list[str]]:
    """Alternatives for a two-waypoint request -> (list, warnings)."""
    from . import alternatives as alt
    if n <= 0:
        return [], []
    if len(snaps) != 2:
        return [], ["alternatives are computed for two-waypoint requests "
                    "only — the single best route was returned"]
    res = alt.find_alternatives(g, snaps[0], snaps[1], n)
    out = []
    for a in res["alternatives"]:
        leg = build_leg(g, a["path"])
        out.append({"distance_m": leg["distance_m"],
                    "duration_s": leg["duration_s"], "legs": [leg],
                    "stretch": round(a["stretch"], 3),
                    "shared_fraction": round(a["shared_fraction"], 3)})
    w = ["alternatives are penalty-method variants on road-class speed "
         "estimates (no traffic); each is within 1.5x the best cost and "
         "shares at most 70% of its length with any other returned route"]
    if len(out) < n:
        w.append(f"only {len(out)} of {n} requested alternatives satisfy "
                 "the stretch/overlap limits")
    return out, w


# ------------------------------------------------------------- service

class RoutingService:
    def __init__(self, conn, actor: str = "meridian/routing"):
        self.conn = conn
        self.actor = actor

    # -- route ---------------------------------------------------------
    def route(self, coordinates: list, profile: str = "car",
              objective: str = "fastest", generation_id=None,
              alternatives: int = 0, *,
              strict_direction: bool = False) -> dict:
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
        g = graph_for(self.conn, gid, profile, objective,
                      strict_direction=strict_direction)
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
        unknown_m = 0.0
        warnings = ["speeds are road-class estimates, not measurements",
                    "access restrictions may be incomplete — source "
                    "lacks access tags"]
        if getattr(g, "direction_unknown", False) and not strict_direction:
            warnings.append(
                "road direction is unknown in the source — both "
                "directions were routed under an exploratory "
                "assumption, not verified two-way travel")
        for a, b in zip(snaps, snaps[1:], strict=False):
            path = g.route(a, b)
            if path is None:
                msg = ("no path between waypoints "
                       f"({a['point']} -> {b['point']})")
                if strict_direction:
                    msg += (" — strict_direction excludes unknown-"
                            "direction edges")
                return {"error": "no_route", "message": msg}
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
            unknown_m += asm.get("unknown_direction_m", 0.0)
        alts, alt_w = alternatives_for(g, snaps, alternatives)
        warnings.extend(alt_w)
        quality = exploratory_assumptions(
            g, unknown_direction_m=unknown_m, total_distance_m=total_d)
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
            "alternatives": alts,
            "warnings": warnings,
            "strict_direction": bool(strict_direction),
            **quality,
        }

    # -- matrix ---------------------------------------------------------
    def matrix(self, sources: list, targets: list, profile: str = "car",
               generation_id=None, *,
               strict_direction: bool = False) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        if len(sources) * len(targets) > MAX_MATRIX_CELLS:
            return {"error": "matrix_too_large",
                    "message": f"max {MAX_MATRIX_CELLS} cells"}
        g = graph_for(self.conn, gid, profile, "fastest",
                      strict_direction=strict_direction)
        eidx = _edge_index(g)

        def snap(c):
            """(edge_index, fraction) for a coordinate, or None."""
            s = snap_edge(self.conn, gid, c[0], c[1])
            if s is None:
                return None
            ei = eidx.get(s["edge_id"])
            if ei is None:
                return None
            return ei, s["fraction"]

        src_snaps = [snap(c) for c in sources]
        tgt_snaps = [snap(c) for c in targets]
        if any(s is None for s in src_snaps + tgt_snaps):
            return {"error": "no_nearby_network"}

        # duration: seeded Dijkstra per source (virtual mid-edge origin)
        durs = [g.dijkstra_seeded(g.snap_seeds(ei, f))
                for ei, f in src_snaps]
        # distance: same on the shortest-objective graph (cost=metres)
        g_short = graph_for(self.conn, gid, profile, "shortest",
                            strict_direction=strict_direction)
        dshorts = [g_short.dijkstra_seeded(g_short.snap_seeds(ei, f))
                   for ei, f in src_snaps]

        cells: list[list[dict[str, object]]] = []
        for i, (sei, sf) in enumerate(src_snaps):
            row: list[dict[str, object]] = []
            dd, ds = durs[i], dshorts[i]
            for tei, tf in tgt_snaps:
                if sei == tei and abs(sf - tf) < 1e-9:
                    row.append({"duration_s": 0.0, "distance_m": 0.0,
                                "reachable": True})
                    continue
                # same-edge direct traversal may beat the network path
                direct_d = direct_t = None
                if sei == tei:
                    e = g.edges[sei]
                    span = abs(tf - sf)
                    for d in engine._edge_dirs(
                            e, strict_direction=strict_direction):
                        if d == "f" and tf >= sf:
                            direct_d = g_short._edge_cost(sei, "f") * span
                            direct_t = g._edge_cost(sei, "f") * span
                            break
                        if d == "b" and tf <= sf:
                            direct_d = g_short._edge_cost(sei, "b") * span
                            direct_t = g._edge_cost(sei, "b") * span
                            break
                dur = g.goal_cost(dd, tei, tf)
                dist = g_short.goal_cost(ds, tei, tf)
                if direct_t is not None and (dur is None
                                             or direct_t < dur):
                    dur = direct_t
                if direct_d is not None and (dist is None
                                             or direct_d < dist):
                    dist = direct_d
                if dur is None:
                    row.append({"duration_s": None, "distance_m": None,
                                "reachable": False})
                else:
                    row.append({"duration_s": round(dur, 1),
                                "distance_m": round(dist, 1)
                                if dist is not None else None,
                                "reachable": True})
            cells.append(row)
        quality = exploratory_assumptions(g)
        return {"generation_id": gid, "profile": profile,
                "units": {"duration": "seconds", "distance": "metres"},
                "matrix": cells,
                "strict_direction": bool(strict_direction),
                **quality}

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
                  cost_s: float = 900.0, generation_id=None, *,
                  strict_direction: bool = False) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        if not (0 < cost_s <= ISOCHRONE_MAX_COST_S):
            return {"error": "cost_out_of_range"}
        g = graph_for(self.conn, gid, profile, "fastest",
                      strict_direction=strict_direction)
        eidx = _edge_index(g)
        s = snap_edge(self.conn, gid, lon, lat)
        if s is None:
            return {"error": "no_nearby_network"}
        ei = eidx.get(s["edge_id"])
        if ei is None:
            return {"error": "edge_not_in_profile"}
        # seeded Dijkstra from the mid-edge snap: dist[node] = cost to
        # reach that node leaving the snapped position
        dist = g.dijkstra_seeded(g.snap_seeds(ei, s["fraction"]),
                                 max_cost=cost_s)
        origin_edge = g.edges[ei]
        # collect reached edges: an edge is reached when traversal can
        # START on it within budget — entry-node arrival cost <= cost_s.
        # This is network reachability, NOT a coverage polygon; partial
        # edges beyond budget are excluded rather than hull-inferred.
        reached = []
        total_edges = 0
        for edge in g.edges:
            best = None
            for d in engine._edge_dirs(
                    edge, strict_direction=strict_direction):
                entry = (edge["from_node"] if d == "f"
                         else edge["to_node"])
                c = dist.get(entry)
                if c is not None and c <= cost_s and (
                        best is None or c < best):
                    best = c
            # origin edge: snap point itself is reachable at cost 0
            if edge["edge_id"] == origin_edge["edge_id"]:
                best = 0.0 if best is None else min(best, 0.0)
            if best is None:
                continue
            total_edges += 1
            reached.append({"type": "Feature",
                            "geometry": {"type": "LineString",
                                         "coordinates": edge["coords"]},
                            "properties": {"edge_id": edge["edge_id"],
                                           "name": edge["name"],
                                           "cost_s": round(best, 1)}})
        quality = exploratory_assumptions(g)
        return {"generation_id": gid, "profile": profile,
                "origin": [lon, lat], "cost_s": cost_s,
                "geometry_kind": "network_reachability",
                "note": "features are edges whose traversal can begin "
                        "within cost_s — a network reachability set, "
                        "not a surveyed isochrone polygon",
                "reached_nodes": sum(1 for v in dist.values()
                                     if v <= cost_s),
                "reached_edges": total_edges,
                "features": reached,
                "strict_direction": bool(strict_direction),
                **quality}

    # -- map match ---------------------------------------------------------
    def map_match(self, points: list, profile: str = "car",
                  generation_id=None, radius_m: float = 60.0, *,
                  strict_direction: bool = False) -> dict:
        gid = _gen(self.conn, generation_id)
        if gid is None:
            return {"error": "no_active_graph"}
        if not (2 <= len(points) <= MAX_TRACE_POINTS):
            return {"error": "trace_size",
                    "message": f"2..{MAX_TRACE_POINTS} points"}
        g = graph_for(self.conn, gid, profile, "fastest",
                      strict_direction=strict_direction)
        eidx = _edge_index(g)
        g_short = (graph_for(self.conn, gid, profile, "shortest",
                             strict_direction=strict_direction)
                   if len(points) <= HMM_MAX_POINTS else None)

        # phase 1: candidate sets per trace point
        cand_lists: list = []
        unmatched = []
        for pt in points:
            if isinstance(pt, dict):
                lon, lat = float(pt["lon"]), float(pt["lat"])
            else:
                lon, lat = float(pt[0]), float(pt[1])
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                unmatched.append({"point": [lon, lat],
                                  "reason": "invalid_coordinate"})
                cand_lists.append([])
                continue
            rows = self.conn.execute(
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
                " ORDER BY d LIMIT %s",
                (lon, lat, lon, lat, lon, lat, gid, lon, lat,
                 radius_m, HMM_CANDIDATES)).fetchall()
            cands = []
            for r in rows:
                ei = eidx.get(r[0])
                if ei is None:
                    continue
                ptj = json.loads(r[1])
                cands.append({"edge_id": r[0], "edge_index": ei,
                              "point": ptj, "fraction": float(r[2]),
                              "distance_m": float(r[3])})
            if not cands:
                unmatched.append({"point": [lon, lat]})
            cand_lists.append(cands)

        # phase 2: sequence decoding — Viterbi over candidate sets for
        # short traces; greedy nearest for long ones (documented)
        method = "greedy"
        chosen: list = [None] * len(points)
        if g_short is not None and any(cand_lists):
            method = "viterbi-hmm"
            # process maximal runs of points that have candidates
            i = 0
            while i < len(cand_lists):
                if not cand_lists[i]:
                    i += 1
                    continue
                j = i
                while j < len(cand_lists) and cand_lists[j]:
                    j += 1
                _viterbi_segment(cand_lists[i:j], g, g_short,
                                 chosen, i)
                i = j
        else:
            for i, cands in enumerate(cand_lists):
                if cands:
                    chosen[i] = min(cands, key=lambda c: c["distance_m"])

        matched: list = []
        for _i, c in enumerate(chosen):
            if c is None:
                matched.append(None)
                continue
            matched.append({"edge_id": c["edge_id"],
                            "edge_index": c["edge_index"],
                            "point": c["point"],
                            "fraction": c["fraction"],
                            "distance_m": round(c["distance_m"], 1)})
        # stitch matched edge geometry in order
        coords: list = []
        for m in matched:
            if m is None:
                continue
            g.edges[m["edge_index"]]
            sub = segment_coords(g, {"edge_index": m["edge_index"],
                                     "dir": "f", "f0": 0.0, "f1": 1.0})
            if coords and sub and coords[-1] == sub[0]:
                coords.extend(sub[1:])
            else:
                coords.extend(sub)
        quality = ("good" if not unmatched and all(
            m and m["distance_m"] <= radius_m / 2 for m in matched)
            else "degraded" if matched else "poor")
        from . import map_match_qc
        match_payload = {
            "generation_id": gid, "profile": profile,
            "method": method,
            "points": len(points),
            # Count retained for API compatibility; detailed rows in matches.
            "matched": sum(1 for m in matched if m),
            "matches": matched,
            "unmatched": unmatched, "quality": quality,
            "geometry": {"type": "LineString", "coordinates": coords},
            "strict_direction": bool(strict_direction),
            **exploratory_assumptions(g),
        }
        match_payload["qc"] = map_match_qc.summarize_map_match(match_payload)
        return match_payload


def _viterbi_segment(cands: list, g: engine.RoutingGraph,
                     g_short: engine.RoutingGraph,
                     chosen: list, offset: int) -> None:
    """Viterbi decode one run of candidate lists into `chosen`.

    Emission score: snap distance in metres.
    Transition score: |routable distance - great-circle distance|
    between consecutive candidate projections, in metres. Unreachable
    transitions are infinite. This is a heuristic sequence decoder —
    probabilities are not calibrated; quality is reported honestly.
    """
    n = len(cands)
    # dp[j] = best score ending at candidate j of current point
    dp = [c["distance_m"] * HMM_EMISSION_W for c in cands[0]]
    backs: list[list[int]] = [[-1] * len(cands[0])]
    trans_cache: dict[tuple, float] = {}

    def trans(a: dict, b: dict) -> float:
        key = (id(a), id(b))
        if key in trans_cache:
            return trans_cache[key]
        ra = g_short.route(
            {"edge_index": a["edge_index"], "fraction": a["fraction"],
             "point": a["point"]},
            {"edge_index": b["edge_index"], "fraction": b["fraction"],
             "point": b["point"]})
        if ra is None or "error" in ra:
            trans_cache[key] = math.inf
            return math.inf
        gc = network._hav_m(tuple(a["point"]), tuple(b["point"]))
        val = abs(ra["cost"] - gc) * HMM_TRANSITION_W
        trans_cache[key] = val
        return val

    for i in range(1, n):
        new_dp = []
        new_back = []
        for _j, cb in enumerate(cands[i]):
            best_s, best_k = math.inf, -1
            for k, ca in enumerate(cands[i - 1]):
                t = trans(ca, cb)
                if t is math.inf or dp[k] is math.inf:
                    continue
                s = dp[k] + t
                if s < best_s:
                    best_s, best_k = s, k
            emit = cb["distance_m"] * HMM_EMISSION_W
            new_dp.append(best_s + emit if best_k >= 0 else math.inf)
            new_back.append(best_k)
        dp, backs = new_dp, backs + [new_back]

    # all-inf path (e.g. disconnected candidates) -> fall back to
    # per-point nearest rather than fabricating a route
    if all(math.isinf(v) for v in dp):
        for i, cs in enumerate(cands):
            chosen[offset + i] = min(cs, key=lambda c: c["distance_m"])
        return
    k = min(range(len(dp)), key=lambda x: dp[x])
    path = [0] * n
    path[-1] = k
    for i in range(n - 1, 0, -1):
        k = backs[i][k]
        path[i - 1] = k if k >= 0 else 0
    for i, cs in enumerate(cands):
        chosen[offset + i] = cs[path[i]]


# maneuver generation lives in navigate.py; imported lazily to avoid
# circulars at module import time in tests.
def navigate_maneuvers(g, path):
    from . import navigate
    return navigate.maneuvers(g, path)
