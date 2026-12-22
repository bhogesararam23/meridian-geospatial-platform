"""In-process routing engine over a loaded graph generation (GEO-0008).

Graph model: nodes are points; edges are directed-capable segments with
a canonical from->to geometry. `oneway` selects allowed traversal:
'no' both directions, 'yes' from->to, 'reverse' to->from. Turn
restrictions are enforced at expansion time using actual turn bearings
classified into the same vocabulary as navigate.py.

Algorithms: A* (consistent great-circle heuristic) for point-to-point;
Dijkstra for matrix rows and isochrones; greedy candidate matching for
map-match v1. All costs are seconds (or metres for objective='shortest').
"""
from __future__ import annotations

import heapq
import math
from collections import defaultdict

from . import costing, network

EARTH_R_M = 6_371_008.8
MAX_SPEED_MPS = 45.0   # heuristic admissibility bound (car ~105km/h=29m/s; margin)


def _bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Initial bearing degrees 0..360 from a->b (lon,lat)."""
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    dl = lon2 - lon1
    y = math.sin(dl) * math.cos(lat2)
    x = (math.cos(lat1) * math.sin(lat2)
         - math.sin(lat1) * math.cos(lat2) * math.cos(dl))
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def turn_kind(delta_deg: float) -> str:
    """Classify signed turn delta (-180..180) into restriction kinds."""
    a = abs(delta_deg)
    if a > 150:
        return "uturn" if delta_deg > 0 else "uturn"  # sign handled by caller
    side = "right" if delta_deg > 0 else "left"  # bearings clockwise from N
    if a <= 30:
        return "straight"
    if a <= 75:
        return f"slight_{side}"
    if a <= 150:
        return f"turn_{side}"
    return "sharp" + ("_" + side if side else "")


_KIND_MAP = {
    "straight": "no_straight_on",
    "uturn": "no_u_turn",
    "slight_left": "no_left_turn",
    "turn_left": "no_left_turn",
    "sharp_left": "no_left_turn",
    "slight_right": "no_right_turn",
    "turn_right": "no_right_turn",
    "sharp_right": "no_right_turn",
}
_ONLY_MAP = {
    "straight": "only_straight_on",
    "slight_left": "only_left_turn", "turn_left": "only_left_turn",
    "sharp_left": "only_left_turn",
    "slight_right": "only_right_turn", "turn_right": "only_right_turn",
    "sharp_right": "only_right_turn",
}


def _edge_dirs(edge: dict, *, strict_direction: bool = False) -> list[str]:
    """Allowed traversal directions: 'f' = from->to, 'b' = to->from.

    Delegates to ``directionality.traversal_dirs``. ``unknown`` (source
    lacks direction data, e.g. TIGER) is routed both ways as an explicit
    exploratory assumption — callers must disclose it; it is NOT a
    verified two-way assertion (``oneway=no``).

    When ``strict_direction`` is true, ``unknown`` edges are not
    traversable (hard refusal rather than the exploratory both-ways
    assumption — issue #46).
    """
    from .directionality import normalize_oneway, traversal_dirs
    ow = normalize_oneway(edge.get("oneway", "unknown"))
    if strict_direction and ow == "unknown":
        return []
    return list(traversal_dirs(ow))


def _dir_coords(edge: dict, direction: str):
    """Coords ordered in travel direction."""
    return edge["coords"] if direction == "f" else list(reversed(edge["coords"]))


def _bearing_in_out(in_coords, out_coords) -> float:
    """Signed turn angle at the shared node, degrees -180..180.

    Positive maps to a right turn in ``turn_kind`` (clockwise-from-N
    bearings); negative maps to left. Do not invert this without
    updating Rust ``edge_route::turn_kind`` parity tests.
    """
    b_in = _bearing(in_coords[-2], in_coords[-1])
    b_out = _bearing(out_coords[0], out_coords[1])
    d = (b_out - b_in + 180) % 360 - 180
    return d


class RoutingGraph:
    """Loaded, query-ready view of one routing_graph_generation."""

    def __init__(self, generation_id: str, profile: str,
                 objective: str = "fastest"):
        self.generation_id = generation_id
        self.profile = profile
        self.objective = objective          # 'fastest' | 'shortest'
        self.nodes: dict[int, tuple] = {}   # node_id -> (lon,lat)
        self.edges: list[dict] = []
        # adjacency: node -> [(edge_idx, to_node, dir, cost, length)]
        self.adj: dict[int, list] = defaultdict(list)
        self.restrictions: dict[tuple, list] = defaultdict(list)
        self._cum: list[list[float]] = []   # cumulative m per edge coords
        # True when any loaded edge has oneway='unknown' — responses
        # must disclose that both-direction routing is an assumption,
        # not source-verified two-way travel.
        self.direction_unknown = False
        # When True, unknown-direction edges are omitted from adjacency
        # (strict_direction request opt-out — issue #46).
        self.strict_direction = False

    # ---------------------------------------------------------- loading

    @classmethod
    def load(cls, conn, generation_id: str, profile: str,
             objective: str = "fastest", *,
             strict_direction: bool = False) -> RoutingGraph:
        g = cls(generation_id, profile, objective)
        g.strict_direction = bool(strict_direction)
        for nid, lon, lat in conn.execute(
                "SELECT node_id, ST_X(point), ST_Y(point)"
                " FROM routing_nodes WHERE generation_id=%s",
                (generation_id,)):
            g.nodes[nid] = (lon, lat)
        rows = conn.execute(
            "SELECT edge_id, from_node, to_node,"
            " ST_AsGeoJSON(geom)::json->>'coordinates' coords,"
            " length_m, road_class, road_kind, name, oneway,"
            " access_vehicle, access_bicycle, access_foot,"
            " maxspeed_kmh, surface, toll, source_feature_id,"
            " licence_domain"
            " FROM routing_edges WHERE generation_id=%s"
            " ORDER BY edge_id", (generation_id,)).fetchall()
        for r in rows:
            import json as _json
            coords = [tuple(p) for p in _json.loads(r[3])]
            edge = {
                "edge_id": r[0], "from_node": r[1], "to_node": r[2],
                "coords": coords, "length_m": float(r[4]),
                "road_class": r[5], "road_kind": r[6], "name": r[7],
                "oneway": r[8] or "unknown",
                "access": {"access_vehicle": r[9],
                           "access_bicycle": r[10],
                           "access_foot": r[11]},
                "maxspeed_kmh": r[12], "surface": r[13], "toll": r[14],
                "source_feature_id": r[15], "licence_domain": r[16],
            }
            if not costing.traversable(profile, {
                    costing.PROFILES[profile]["access"]:
                    edge["access"][costing.PROFILES[profile]["access"]]}):
                continue
            g.edges.append(edge)
            if edge["oneway"] == "unknown":
                g.direction_unknown = True
            ei = len(g.edges) - 1
            g._cum.append(_cumulative(coords))
            speed = costing.edge_speed_kmh(
                profile, edge["road_class"], edge["maxspeed_kmh"])
            cost_full = (edge["length_m"] / (speed / 3.6)
                         if g.objective == "fastest"
                         else edge["length_m"])
            for d in _edge_dirs(edge, strict_direction=g.strict_direction):
                a, b = (edge["from_node"], edge["to_node"]) \
                    if d == "f" else (edge["to_node"], edge["from_node"])
                g.adj[a].append((ei, b, d, cost_full, edge["length_m"]))
        # turn restrictions
        for via, ein, eout, kind in conn.execute(
                "SELECT via_node, in_edge, out_edge, kind"
                " FROM routing_turn_restrictions WHERE generation_id=%s",
                (generation_id,)):
            g.restrictions[(via, ein, eout)].append(kind)
        return g

    @classmethod
    def from_topology(cls, topo: dict, profile: str,
                      objective: str = "fastest",
                      restrictions=None, *,
                      strict_direction: bool = False) -> RoutingGraph:
        """Build a query-ready graph directly from network.build_topology
        output — used by tests and offline tooling (no DB)."""
        g = cls("synthetic", profile, objective)
        g.strict_direction = bool(strict_direction)
        g.nodes = {nid: coord for nid, coord in topo["nodes"]}
        for e0 in topo["edges"]:
            edge = dict(e0)
            edge["edge_id"] = e0.get("edge_id", len(g.edges))
            edge["access"] = {
                "access_vehicle": e0.get("access_vehicle", "unknown"),
                "access_bicycle": e0.get("access_bicycle", "unknown"),
                "access_foot": e0.get("access_foot", "unknown")}
            if not costing.traversable(
                    profile, {costing.PROFILES[profile]["access"]:
                              edge["access"][costing.PROFILES[profile]
                                             ["access"]]}):
                continue
            g.edges.append(edge)
            if edge.get("oneway", "unknown") == "unknown":
                g.direction_unknown = True
            ei = len(g.edges) - 1
            g._cum.append(_cumulative(edge["coords"]))
            speed = costing.edge_speed_kmh(profile, edge["road_class"],
                                           edge.get("maxspeed_kmh"))
            cost_full = (edge["length_m"] / (speed / 3.6)
                         if objective == "fastest" else edge["length_m"])
            for d in _edge_dirs(edge, strict_direction=g.strict_direction):
                a, b = ((edge["from_node"], edge["to_node"]) if d == "f"
                        else (edge["to_node"], edge["from_node"]))
                g.adj[a].append((ei, b, d, cost_full, edge["length_m"]))
        for (via, ein, eout), kinds in (restrictions or {}).items():
            g.restrictions[(via, ein, eout)] = kinds
        return g

    # ---------------------------------------------------------- queries

    def _turn_penalty(self) -> float:
        """Seconds added per turn for time objectives only.

        Mixing turn_penalty_s into ``objective=shortest`` (metres) biased
        path choice versus true shortest distance; Rust shortest omits it.
        """
        if self.objective == "shortest":
            return 0.0
        return costing.turn_penalty_s(self.profile)

    def _edge_cost(self, ei: int, direction: str) -> float:
        e = self.edges[ei]
        if self.objective == "shortest":
            return e["length_m"]
        speed = costing.edge_speed_kmh(
            self.profile, e["road_class"], e["maxspeed_kmh"])
        return e["length_m"] / (speed / 3.6)

    def _partial_cost(self, ei: int, direction: str,
                      frac_from: float) -> float:
        """Cost of traversing edge ei in `direction` starting at
        fraction frac_from (0=entry node .. 1=exit node) of the
        directed geometry."""
        self.edges[ei]
        full = self._edge_cost(ei, direction)
        return full * max(0.0, 1.0 - frac_from)

    def snap_fraction(self, ei: int, point: tuple[float, float]) -> float:
        """Fraction along directed coords nearest to `point` — used for
        endpoint costs; projection itself is done in PostGIS."""
        raise NotImplementedError  # service layer computes via SQL

    def _heur(self, node: int, goal: tuple[float, float]) -> float:
        lon, lat = self.nodes[node]
        d = network._hav_m((lon, lat), goal)
        return d / MAX_SPEED_MPS if self.objective == "fastest" else d

    def _turn_blocked(self, via: int, in_ei: int, out_ei: int,
                      in_dir: str, out_dir: str) -> bool:
        """Check turn restrictions at `via`. in_ei was traversed in
        in_dir arriving at via; out_ei leaves via in out_dir."""
        kinds = self.restrictions.get((via, self.edges[in_ei]["edge_id"],
                                       self.edges[out_ei]["edge_id"]))
        if not kinds:
            return False
        in_coords = _dir_coords(self.edges[in_ei], in_dir)
        out_coords = _dir_coords(self.edges[out_ei], out_dir)
        delta = _bearing_in_out(in_coords, out_coords)
        actual = turn_kind(delta)
        for k in kinds:
            if k == "no_u_turn":
                if actual == "uturn":
                    return True
            elif k == "no_straight_on":
                if actual == "straight":
                    return True
            elif k in ("no_left_turn", "no_right_turn"):
                if _KIND_MAP.get(actual) == k:
                    return True
            elif k in ("only_straight_on", "only_left_turn",
                       "only_right_turn"):
                if _ONLY_MAP.get(actual) != k:
                    return True
        return False

    def path_cost(self, path: dict) -> float:
        """UNPENALISED cost of a route() result, accounted exactly as the
        search does (edge cost x span + one turn penalty per transition)."""
        segs = path["segments"]
        c = sum(self._edge_cost(sg["edge_index"], sg["dir"])
                * abs(sg["f1"] - sg["f0"]) for sg in segs)
        return c + max(0, len(segs) - 1) * self._turn_penalty()

    def route(self, start: dict, goal: dict,
              max_expand: int = 400_000,
              edge_penalty: dict | None = None) -> dict | None:
        """A* between two snapped endpoints.

        start/goal: {"edge_index","fraction","point"(lon,lat)} where
        edge_index indexes self.edges and fraction is the position
        along the canonical from->to geometry (0..1, geodesic).
        Returns {"segments","cost","expanded"} or None.

        edge_penalty: optional {edge_index: multiplier >= 1} applied for THIS
        call only (the graph is shared between requests and never mutated).
        Multipliers only raise costs, so the great-circle heuristic stays
        admissible; the returned "cost" is the PENALISED cost.
        """
        pen = edge_penalty or {}
        s_ei, s_frac = start["edge_index"], start["fraction"]
        goal_ei, goal_frac = goal["edge_index"], goal["fraction"]

        # same-edge shortcut: snap points on one edge — direct segment
        if s_ei == goal_ei:
            e = self.edges[s_ei]
            span = abs(goal_frac - s_frac)
            if span <= 0:
                return {"segments": [], "cost": 0.0, "expanded": 0}
            for d in _edge_dirs(e):
                # is direct travel between the two fractions allowed?
                if d == "f" and goal_frac >= s_frac:
                    seg = {"edge_index": s_ei, "dir": "f",
                           "f0": s_frac, "f1": goal_frac}
                elif d == "b" and goal_frac <= s_frac:
                    seg = {"edge_index": s_ei, "dir": "b",
                           "f0": s_frac, "f1": goal_frac}
                else:
                    continue
                cost = self._edge_cost(s_ei, d) * span
                return {"segments": [seg], "cost": cost, "expanded": 0}
            # no allowed direction covers the snap pair (e.g. oneway
            # against travel) — do NOT return None here: a network
            # detour may still exist, so fall through to A*.

        g_edge = self.edges[goal_ei]
        goal_nodes = {g_edge["from_node"], g_edge["to_node"]}
        goal_dirs = set(_edge_dirs(g_edge))

        heap: list = []
        counter = 0
        gscore: dict[int, float] = {}
        parent: dict[int, tuple] = {}   # node -> (prev_node, ei, dir)
        seeds: dict[int, tuple] = {}    # node -> (ei, dir) start edge
        best = {"cost": math.inf, "end": None, "end_dir": None}

        def push(cost, node, ei, d):
            nonlocal counter
            heapq.heappush(
                heap, (cost + self._heur(node, goal["point"]),
                       counter, cost, node, ei, d))
            counter += 1

        for d in _edge_dirs(self.edges[s_ei]):
            # fraction is along canonical from->to coords; remaining
            # distance to the exit node differs per direction
            rem = (1.0 - s_frac) if d == "f" else s_frac
            if rem <= 0:
                continue
            exit_node = (self.edges[s_ei]["to_node"] if d == "f"
                         else self.edges[s_ei]["from_node"])
            c = self._edge_cost(s_ei, d) * rem * pen.get(s_ei, 1.0)
            gscore[exit_node] = c
            seeds[exit_node] = (s_ei, d)
            push(c, exit_node, s_ei, d)

        expanded = 0
        while heap:
            f, _, g, node, ei, d = heapq.heappop(heap)
            if g > gscore.get(node, math.inf) + 1e-9:
                continue
            expanded += 1
            if expanded > max_expand:
                return {"error": "search_limit_exceeded",
                        "expanded": expanded}
            if f >= best["cost"]:
                break  # heuristic consistent: cannot improve
            # goal-edge completion
            if node in goal_nodes:
                for gd in goal_dirs:
                    entry = (g_edge["from_node"] if gd == "f"
                             else g_edge["to_node"])
                    if node != entry:
                        continue
                    # respect turn restriction + penalty onto goal edge
                    if ei != goal_ei and self._turn_blocked(
                            node, ei, goal_ei, d, gd):
                        continue
                    part = (self._edge_cost(goal_ei, gd)
                            * pen.get(goal_ei, 1.0) * (
                        goal_frac if gd == "f" else 1.0 - goal_frac))
                    penalty = (0.0 if ei == goal_ei
                               else self._turn_penalty())
                    total = g + part + penalty
                    if total < best["cost"]:
                        best = {"cost": total, "end": node,
                                "end_dir": gd}
            for ei2, to, d2, ecost, _elen in self.adj.get(node, ()):
                # immediate reversal on the same edge is allowed here —
                # dead ends require it; prohibited u-turns are enforced
                # via routing_turn_restrictions, not blanket bans.
                if self._turn_blocked(node, ei, ei2, d, d2):
                    continue
                ng = (g + ecost * pen.get(ei2, 1.0)
                      + self._turn_penalty())
                if ng + self._heur(to, goal["point"]) >= best["cost"]:
                    continue
                if ng < gscore.get(to, math.inf) - 1e-9:
                    gscore[to] = ng
                    parent[to] = (node, ei2, d2)
                    push(ng, to, ei2, d2)

        if best["end"] is None:
            return None

        # reconstruct: node chain end->...->seed, then edge list
        chain = []
        n = best["end"]
        while n in parent:
            pn, pei, pd = parent[n]
            chain.append((pei, pd, n))
            n = pn
        chain.reverse()
        # seed gives the start-edge traversal
        s_ei2, s_d = seeds[n]
        segments = []
        # start edge partial: canonical frac s_frac -> exit
        if s_d == "f":
            segments.append({"edge_index": s_ei2, "dir": "f",
                             "f0": s_frac, "f1": 1.0})
        else:
            segments.append({"edge_index": s_ei2, "dir": "b",
                             "f0": s_frac, "f1": 0.0})
        for pei, pd, _to in chain:
            segments.append({"edge_index": pei, "dir": pd,
                             "f0": 0.0 if pd == "f" else 1.0,
                             "f1": 1.0 if pd == "f" else 0.0})
        # goal edge partial
        if best["end_dir"] == "f":
            segments.append({"edge_index": goal_ei, "dir": "f",
                             "f0": 0.0, "f1": goal_frac})
        else:
            segments.append({"edge_index": goal_ei, "dir": "b",
                             "f0": 1.0, "f1": goal_frac})
        return {"segments": segments, "cost": best["cost"],
                "expanded": expanded}

    # ------------------------------------------------- other services

    def dijkstra(self, source_node: int, max_cost: float | None = None,
                 max_expand: int = 2_000_000) -> dict[int, float]:
        """Full-graph Dijkstra from a node. Returns {node: cost}."""
        return self.dijkstra_seeded({source_node: 0.0}, max_cost,
                                    max_expand)

    def dijkstra_seeded(self, seeds: dict[int, float],
                        max_cost: float | None = None,
                        max_expand: int = 2_000_000
                        ) -> dict[int, float]:
        """Multi-source Dijkstra from {node: initial_cost} — used for
        matrix/isochrone origins that snap mid-edge (virtual source).
        Returns {node: cost}."""
        dist = dict(seeds)
        heap = [(d, n) for n, d in seeds.items()]
        heapq.heapify(heap)
        expanded = 0
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist.get(u, math.inf):
                continue
            if max_cost is not None and d > max_cost:
                break
            expanded += 1
            if expanded > max_expand:
                break
            for _ei, v, _dir, ecost, _l in self.adj.get(u, ()):
                nd = d + ecost + self._turn_penalty()
                if nd < dist.get(v, math.inf):
                    dist[v] = nd
                    heapq.heappush(heap, (nd, v))
        return dist

    def snap_seeds(self, edge_index: int, fraction: float
                   ) -> dict[int, float]:
        """Virtual-source seeds for a mid-edge snap: cost to leave the
        snapped position toward each allowed exit node."""
        e = self.edges[edge_index]
        seeds: dict = {}
        for d in _edge_dirs(e):
            if d == "f":
                rem = 1.0 - fraction
                if rem > 0:
                    seeds[e["to_node"]] = min(
                        seeds.get(e["to_node"], math.inf),
                        self._edge_cost(edge_index, "f") * rem)
            else:
                rem = fraction
                if rem > 0:
                    seeds[e["from_node"]] = min(
                        seeds.get(e["from_node"], math.inf),
                        self._edge_cost(edge_index, "b") * rem)
        return seeds

    def goal_cost(self, dist: dict[int, float], edge_index: int,
                  fraction: float) -> float | None:
        """Cost to arrive at a mid-edge snap point given node distances
        from a seeded Dijkstra. None if unreachable."""
        e = self.edges[edge_index]
        best = math.inf
        for d in _edge_dirs(e):
            if d == "f":
                node, part = e["from_node"], fraction
            else:
                node, part = e["to_node"], 1.0 - fraction
            dv = dist.get(node)
            if dv is None:
                continue
            best = min(best, dv + self._edge_cost(edge_index, d) * part)
        return None if best is math.inf else best

    def distances_to(self, sources: list[int]) -> dict[int, dict[int, float]]:
        """One Dijkstra per source -> {source: {node: cost}}."""
        return {s: self.dijkstra(s) for s in sources}


def _cumulative(coords) -> list[float]:
    cum = [0.0]
    for i in range(1, len(coords)):
        cum.append(cum[-1] + network._hav_m(coords[i - 1], coords[i]))
    return cum
