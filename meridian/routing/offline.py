"""Offline routing over exported graph packages (GEO-0009 workstream C).

``OfflineRoutingService`` loads a ``.mrgpkg.json.gz`` package
(meridian.routing.package) and answers the same request shapes as
``RoutingService`` — route / matrix / nearest / isochrone / map-match —
with no PostGIS. Differences from the online service, all disclosed in
responses:

- endpoint snapping is a planar equirectangular approximation over
  edge geometry (not ``ST_ClosestPoint``/``ST_LineLocatePoint``);
- fractions are metres-along-geometry, consistent with the engine's
  geodesic sub-path assembly;
- the package is a point-in-time export — it does not see graph
  generations activated after export.
"""
from __future__ import annotations

import math
import os
from collections import defaultdict

from . import costing, engine, package, service
from . import rust_router

MAX_SNAP_M = service.MAX_SNAP_M
MAX_MATRIX_CELLS = service.MAX_MATRIX_CELLS
MAX_TRACE_POINTS = service.MAX_TRACE_POINTS
ISOCHRONE_MAX_COST_S = service.ISOCHRONE_MAX_COST_S
HMM_CANDIDATES = service.HMM_CANDIDATES
HMM_MAX_POINTS = service.HMM_MAX_POINTS

_M_PER_DEG_LAT = 111_320.0


class _SnapIndex:
    """Uniform lon/lat grid over package edges for candidate lookup.

    Edges are indexed by every grid cell their bbox touches; queries
    collect the union over the radius box. Cell size ~2 km — package
    regions are municipal-scale so per-query candidate sets stay small.
    """

    CELL_DEG = 0.02

    def __init__(self, edges: list):
        self.edges = edges
        self.grid: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, e in enumerate(edges):
            coords = e["coords"]
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            x0 = math.floor(min(xs) / self.CELL_DEG)
            x1 = math.floor(max(xs) / self.CELL_DEG)
            y0 = math.floor(min(ys) / self.CELL_DEG)
            y1 = math.floor(max(ys) / self.CELL_DEG)
            for cx in range(x0, x1 + 1):
                for cy in range(y0, y1 + 1):
                    self.grid[(cx, cy)].append(i)

    def candidates(self, lon: float, lat: float,
                   radius_m: float) -> list[int]:
        dlat = radius_m / _M_PER_DEG_LAT
        kx = _M_PER_DEG_LAT * math.cos(math.radians(lat))
        dlon = radius_m / kx if kx > 1.0 else 180.0
        cx0 = math.floor((lon - dlon) / self.CELL_DEG)
        cx1 = math.floor((lon + dlon) / self.CELL_DEG)
        cy0 = math.floor((lat - dlat) / self.CELL_DEG)
        cy1 = math.floor((lat + dlat) / self.CELL_DEG)
        out: set[int] = set()
        for cx in range(cx0, cx1 + 1):
            for cy in range(cy0, cy1 + 1):
                out.update(self.grid.get((cx, cy), ()))
        return list(out)


def _snap_on_coords(coords: list, lon: float, lat: float):
    """Project (lon,lat) onto a coord list in a local equirectangular
    frame centred on the query point.

    Returns (distance_m, fraction, snapped_[lon,lat]) — fraction is the
    metres-along-geometry position in [0,1]."""
    kx = _M_PER_DEG_LAT * math.cos(math.radians(lat))
    ky = _M_PER_DEG_LAT
    pts = [((c[0] - lon) * kx, (c[1] - lat) * ky) for c in coords]
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0],
                                        pts[i][1] - pts[i - 1][1]))
    total = cum[-1] or 1e-9
    best = None
    for i in range(1, len(pts)):
        ax, ay = pts[i - 1]
        bx, by = pts[i]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / l2))
        qx, qy = ax + t * dx, ay + t * dy
        d = math.hypot(qx, qy)
        if best is None or d < best[0]:
            seglen = math.sqrt(l2)
            frac = (cum[i - 1] + t * seglen) / total
            best = (d, min(1.0, max(0.0, frac)),
                    [lon + qx / kx, lat + qy / ky])
    return best


class OfflineRoutingService:
    """Request-level facade over an exported graph package."""

    def __init__(self, package_path: str | None = None,
                 actor: str = "meridian/offline", *,
                 _loaded: tuple | None = None,
                 package_key: str | None = None):
        if _loaded is not None:
            self.meta, self.topo, self.restrictions = _loaded
            self.package_path = package_path
            self.package_key = package_key
        elif package_path:
            self.meta, self.topo, self.restrictions = package.load(
                package_path)
            self.package_path = package_path
            self.package_key = package_key
        else:
            raise ValueError(
                "OfflineRoutingService requires package_path or _loaded")
        self.generation_id = self.meta["generation_id"]
        self.actor = actor
        self._graphs: dict[tuple, engine.RoutingGraph] = {}
        self._index = _SnapIndex(self.topo["edges"])
        self._rust: rust_router.MrgbinRouter | None | bool = False

    def _maybe_rust_router(self) -> rust_router.MrgbinRouter | None:
        """Lazy keep-alive Rust router when opted in via env.

        Requires ``MERIDIAN_RUST_ROUTER=1`` and ``MERIDIAN_MRGBIN`` path
        (plus a ``meridian-geo`` binary). Default remains pure Python.
        """
        if self._rust is False:
            if not rust_router.rust_router_enabled():
                self._rust = None
            else:
                mrg = os.environ.get("MERIDIAN_MRGBIN", "").strip()
                if not mrg or not os.path.isfile(mrg):
                    self._rust = None
                else:
                    try:
                        self._rust = rust_router.MrgbinRouter(mrg)
                    except Exception:
                        self._rust = None
        if isinstance(self._rust, rust_router.MrgbinRouter):
            return self._rust
        return None

    def close(self) -> None:
        """Release optional Rust keep-alive process."""
        if isinstance(self._rust, rust_router.MrgbinRouter):
            self._rust.close()
        self._rust = None

    @classmethod
    def from_store(cls, package_meta: dict, store=None,
                   actor: str = "meridian/offline"):
        """Build from a ``stats.package`` locator (content-addressed key)."""
        loaded = package.load_from_store(package_meta, store=store)
        return cls(_loaded=loaded, package_key=package_meta.get("key"),
                   actor=actor)

    @classmethod
    def from_generation(cls, conn, generation_id: str, store=None,
                        actor: str = "meridian/offline"):
        """Resolve ``stats.package`` for a generation and load it."""
        pkg = package.package_record(conn, generation_id)
        if pkg is None:
            raise ValueError(
                f"generation {generation_id} has no published package")
        return cls.from_store(pkg, store=store, actor=actor)

    # ---------------------------------------------------------- graphs

    def _graph(self, profile: str, objective: str = "fastest"
               ) -> engine.RoutingGraph:
        key = (profile, objective)
        g = self._graphs.get(key)
        if g is None:
            g = engine.RoutingGraph.from_topology(
                self.topo, profile, objective, self.restrictions)
            self._graphs[key] = g
        return g

    # ---------------------------------------------------------- snapping

    def _snaps(self, lon: float, lat: float, max_m: float,
               limit: int) -> list[dict]:
        """Up to `limit` nearest package edges within max_m, sorted by
        distance. Each result: edge_id, point, fraction, distance_m."""
        out = []
        for i in self._index.candidates(lon, lat, max_m):
            e = self.topo["edges"][i]
            s = _snap_on_coords(e["coords"], lon, lat)
            if s is None or s[0] > max_m:
                continue
            out.append({"edge_id": e["edge_id"],
                        "pkg_index": i,
                        "point": s[2], "fraction": s[1],
                        "distance_m": s[0]})
        out.sort(key=lambda r: r["distance_m"])
        return out[:limit]

    def _snap_one(self, lon: float, lat: float,
                  max_m: float = MAX_SNAP_M) -> dict | None:
        r = self._snaps(lon, lat, max_m, 1)
        return r[0] if r else None

    def _warnings(self, g: engine.RoutingGraph,
                  alternatives: int = 0) -> list[str]:
        w = ["offline package — endpoint snapping is a planar "
             "approximation, not PostGIS geodesy",
             "speeds are road-class estimates, not measurements",
             "access restrictions may be incomplete — source "
             "lacks access tags"]
        if getattr(g, "direction_unknown", False):
            w.append("road direction is unknown in the source — both "
                     "directions were routed under an exploratory "
                     "assumption, not verified two-way travel")
        return w

    # ------------------------------------------------------------- route

    def route(self, coordinates: list, profile: str = "car",
              objective: str = "fastest", alternatives: int = 0,
              **kwargs) -> dict:
        # kwargs may include strict_direction (#46); package path still
        # uses exploratory graph unless rebuilt — disclose via online path.
        if profile not in costing.PROFILES:
            return {"error": "unsupported_profile",
                    "message": f"profile must be one of "
                               f"{sorted(costing.PROFILES)}"}
        if objective not in ("fastest", "shortest"):
            return {"error": "unsupported_objective"}
        if not (2 <= len(coordinates) <= 25):
            return {"error": "waypoint_count",
                    "message": "2..25 waypoints required"}
        g = self._graph(profile, objective)
        eidx = service._edge_index(g)

        snaps = []
        for c in coordinates:
            lon, lat = float(c[0]), float(c[1])
            if not (-180 <= lon <= 180 and -90 <= lat <= 90) \
                    or not (math.isfinite(lon) and math.isfinite(lat)):
                return {"error": "invalid_coordinate",
                        "message": f"coordinate out of range: {c}"}
            s = self._snap_one(lon, lat)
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
                          "point": tuple(s["point"]),
                          "snap_m": s["distance_m"],
                          "edge_id": s["edge_id"],
                          "pkg_index": s["pkg_index"]})

        legs = []
        total_d = total_t = 0.0
        used_rust = False
        rr = self._maybe_rust_router() if alternatives == 0 else None
        for a, b in zip(snaps, snaps[1:], strict=False):
            path = None
            if rr is not None:
                rust = rr.route(
                    start_edge=a["pkg_index"], start_frac=a["fraction"],
                    goal_edge=b["pkg_index"], goal_frac=b["fraction"],
                    objective=objective)
                path = rust_router.path_from_rust_result(g, rust)
                if path is not None:
                    used_rust = True
            if path is None:
                path = g.route(a, b)
            if path is None:
                return {"error": "no_route",
                        "message": "no path between waypoints "
                                   f"({a['point']} -> {b['point']})"}
            if "error" in path:
                return {"error": path["error"],
                        "message": "route search limit exceeded"}
            asm = service.assemble_route(g, path)
            legs.append({"geometry": asm["geometry"],
                         "distance_m": asm["distance_m"],
                         "duration_s": asm["duration_s"],
                         "edge_refs": asm["edge_refs"],
                         "maneuvers": service.navigate_maneuvers(g, path)})
            total_d += asm["distance_m"]
            total_t += asm["duration_s"]
        alts, alt_w = service.alternatives_for(g, snaps, alternatives)
        warnings = self._warnings(g, alternatives) + alt_w
        if used_rust:
            if (rr is not None and getattr(rr, "prefer_alt", False)
                    and getattr(rr, "alt_ready", False)):
                warnings.append(
                    "route search via rust mrgbin edge-ALT keep-alive "
                    "(opt-in; shortest only)")
            else:
                warnings.append(
                    "route search via rust mrgbin keep-alive (opt-in)")
        return {
            "generation_id": self.generation_id, "profile": profile,
            "objective": objective,
            "costing_version": costing.COSTING_VERSION,
            "offline": True,
            "router": "rust_mrgbin" if used_rust else "python",
            "package": {"sha256": self.meta.get("payload_sha256"),
                        "licence_domains":
                            self.meta.get("licence_domains")},
            "distance_m": round(total_d, 1),
            "duration_s": round(total_t, 1),
            "legs": legs,
            "waypoints": [{"position": list(s["point"]),
                           "snap_distance_m": round(s["snap_m"], 1),
                           "edge_id": s["edge_id"]} for s in snaps],
            "alternatives": alts,
            "warnings": warnings}

    # ------------------------------------------------------------- matrix

    def matrix(self, sources: list, targets: list,
               profile: str = "car") -> dict:
        if len(sources) * len(targets) > MAX_MATRIX_CELLS:
            return {"error": "matrix_too_large",
                    "message": f"max {MAX_MATRIX_CELLS} cells"}
        g = self._graph(profile, "fastest")
        g_short = self._graph(profile, "shortest")
        eidx = service._edge_index(g)

        def snap(c):
            s = self._snap_one(float(c[0]), float(c[1]))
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

        durs = [g.dijkstra_seeded(g.snap_seeds(ei, f))
                for ei, f in src_snaps]
        dshorts = [g_short.dijkstra_seeded(g_short.snap_seeds(ei, f))
                   for ei, f in src_snaps]

        cells = []
        for i, (sei, sf) in enumerate(src_snaps):
            row = []
            dd, ds = durs[i], dshorts[i]
            for tei, tf in tgt_snaps:
                if sei == tei and abs(sf - tf) < 1e-9:
                    row.append({"duration_s": 0.0, "distance_m": 0.0,
                                "reachable": True})
                    continue
                direct_d = direct_t = None
                if sei == tei:
                    e = g.edges[sei]
                    span = abs(tf - sf)
                    for d in engine._edge_dirs(e):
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
        return {"generation_id": self.generation_id, "profile": profile,
                "offline": True, "units": {"duration": "seconds",
                                           "distance": "metres"},
                "matrix": cells}

    # ------------------------------------------------------------- nearest

    def nearest(self, lon: float, lat: float, max_m: float = MAX_SNAP_M,
                limit: int = 5) -> dict:
        snaps = self._snaps(float(lon), float(lat), max_m,
                            min(limit, 20))
        pkg_edges = self.topo["edges"]
        return {"generation_id": self.generation_id,
                "offline": True, "query": [lon, lat],
                "results": [
                    {"edge_id": s["edge_id"],
                     "name": pkg_edges[s["pkg_index"]].get("name"),
                     "road_class": pkg_edges[s["pkg_index"]]
                     .get("road_class"),
                     "licence_domain": pkg_edges[s["pkg_index"]]
                     .get("licence_domain"),
                     "snapped": s["point"],
                     "fraction": round(s["fraction"], 6),
                     "distance_m": round(s["distance_m"], 1)}
                    for s in snaps]}

    # ---------------------------------------------------------- isochrone

    def isochrone(self, lon: float, lat: float, profile: str = "car",
                  cost_s: float = 900.0) -> dict:
        if not (0 < cost_s <= ISOCHRONE_MAX_COST_S):
            return {"error": "cost_out_of_range"}
        g = self._graph(profile, "fastest")
        eidx = service._edge_index(g)
        s = self._snap_one(float(lon), float(lat))
        if s is None:
            return {"error": "no_nearby_network"}
        ei = eidx.get(s["edge_id"])
        if ei is None:
            return {"error": "edge_not_in_profile"}
        dist = g.dijkstra_seeded(g.snap_seeds(ei, s["fraction"]),
                                 max_cost=cost_s)
        origin_edge = g.edges[ei]
        reached = []
        total_edges = 0
        for edge in g.edges:
            best = None
            for d in engine._edge_dirs(edge):
                entry = (edge["from_node"] if d == "f"
                         else edge["to_node"])
                c = dist.get(entry)
                if c is not None and c <= cost_s and (
                        best is None or c < best):
                    best = c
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
        return {"generation_id": self.generation_id, "profile": profile,
                "offline": True, "origin": [lon, lat], "cost_s": cost_s,
                "geometry_kind": "network_reachability",
                "note": "features are edges whose traversal can begin "
                        "within cost_s — a network reachability set, "
                        "not a surveyed isochrone polygon",
                "reached_nodes": sum(1 for v in dist.values()
                                     if v <= cost_s),
                "reached_edges": total_edges,
                "features": reached}

    # ----------------------------------------------------------- map match

    def map_match(self, points: list, profile: str = "car",
                  radius_m: float = 60.0) -> dict:
        if not (2 <= len(points) <= MAX_TRACE_POINTS):
            return {"error": "trace_size",
                    "message": f"2..{MAX_TRACE_POINTS} points"}
        g = self._graph(profile, "fastest")
        g_short = (self._graph(profile, "shortest")
                   if len(points) <= HMM_MAX_POINTS else None)
        eidx = service._edge_index(g)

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
            cands = []
            for s in self._snaps(lon, lat, radius_m, HMM_CANDIDATES):
                ei = eidx.get(s["edge_id"])
                if ei is None:
                    continue
                cands.append({"edge_id": s["edge_id"], "edge_index": ei,
                              "point": s["point"],
                              "fraction": s["fraction"],
                              "distance_m": s["distance_m"]})
            if not cands:
                unmatched.append({"point": [lon, lat]})
            cand_lists.append(cands)

        method = "greedy"
        chosen: list = [None] * len(points)
        if g_short is not None and any(cand_lists):
            method = "viterbi-hmm"
            i = 0
            while i < len(cand_lists):
                if not cand_lists[i]:
                    i += 1
                    continue
                j = i
                while j < len(cand_lists) and cand_lists[j]:
                    j += 1
                service._viterbi_segment(cand_lists[i:j], g, g_short,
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
        coords: list = []
        for m in matched:
            if m is None:
                continue
            sub = service.segment_coords(
                g, {"edge_index": m["edge_index"], "dir": "f",
                    "f0": 0.0, "f1": 1.0})
            if coords and sub and coords[-1] == sub[0]:
                coords.extend(sub[1:])
            else:
                coords.extend(sub)
        quality = ("good" if not unmatched and all(
            m and m["distance_m"] <= radius_m / 2 for m in matched)
            else "degraded" if matched else "poor")
        return {"generation_id": self.generation_id, "profile": profile,
                "offline": True, "method": method,
                "points": len(points),
                "matched": sum(1 for m in matched if m),
                "unmatched": unmatched, "quality": quality,
                "geometry": {"type": "LineString", "coordinates": coords}}
