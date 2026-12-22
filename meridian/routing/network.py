"""Road-network topology construction (GEO-0008).

Turns raw road features (LineStrings in CRS84 lon/lat) into a noded
directed-edge graph:

- A coordinate becomes a *node* when it is an endpoint of any line
  part, or when the same coordinate appears as a vertex in two or
  more distinct features (a real intersection). Interior vertices that
  only one feature passes through stay shape points, not nodes —
  crossings without shared vertices are NOT connected (conservative:
  better a missing link than a false junction; grade-separated
  crossings therefore never merge unless the source nodes them).
- Each maximal run between consecutive node coordinates becomes one
  edge, keeping interior vertices as shape.
- Coordinates are keyed at 6 decimal places (~0.1 m); TIGER/Line and
  OSM both node intersections with coincident coordinates well inside
  that tolerance.

Everything is deterministic: node/edge ids are assigned in sorted
coordinate order, so identical input produces identical graphs.
"""
from __future__ import annotations

import math
from collections import defaultdict

COORD_DP = 6
EARTH_R_M = 6_371_008.8


def _key(lon: float, lat: float) -> tuple[float, float]:
    return (round(lon, COORD_DP), round(lat, COORD_DP))


def _hav_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Haversine metres between (lon,lat) pairs."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_R_M * math.asin(min(1.0, math.sqrt(h)))


def path_length_m(coords: list[tuple[float, float]]) -> float:
    return sum(_hav_m(coords[i], coords[i + 1])
               for i in range(len(coords) - 1))


def build_topology(features: list[dict]) -> dict:
    """features: [{"parts": [[(lon,lat),...], ...], "attrs": {...}}]

    Returns {"nodes": [(node_id,(lon,lat))...],
             "edges": [{from_node,to_node,coords,name,...}],
             "stats": {...}}
    """
    # pass 1: vertex incidence — which features touch each coord
    incidence: dict[tuple[float, float], set[int]] = defaultdict(set)
    endpoints: set[tuple[float, float]] = set()
    for fi, feat in enumerate(features):
        seen_here: set[tuple[float, float]] = set()
        for part in feat["parts"]:
            if len(part) < 2:
                continue
            for c in part:
                k = _key(*c)
                if k not in seen_here:
                    incidence[k].add(fi)
                    seen_here.add(k)
            endpoints.add(_key(*part[0]))
            endpoints.add(_key(*part[-1]))

    node_coords = endpoints | {k for k, fs in incidence.items()
                               if len(fs) >= 2}
    # deterministic id assignment
    node_list = sorted(node_coords)
    node_id = {k: i for i, k in enumerate(node_list)}

    edges: list[dict] = []
    stats: dict[str, float | int] = {
        "features_in": len(features), "parts_in": 0,
        "degenerate_parts": 0, "duplicate_edges": 0,
        "max_node_degree": 0}
    degree: dict[int, int] = defaultdict(int)

    for feat in features:
        attrs = feat.get("attrs", {})
        for part in feat["parts"]:
            stats["parts_in"] += 1
            if len(part) < 2:
                stats["degenerate_parts"] += 1
                continue
            keys = [_key(*c) for c in part]
            # indices where a node coordinate occurs
            node_idx = [i for i, k in enumerate(keys) if k in node_id]
            if len(node_idx) < 2:
                stats["degenerate_parts"] += 1
                continue
            for a, b in zip(node_idx, node_idx[1:], strict=False):
                if a == b:
                    continue
                seg = part[a:b + 1]
                if len({_key(*c) for c in seg}) < 2:
                    continue
                length = path_length_m(seg)
                if length <= 0:
                    continue
                fn, tn = node_id[keys[a]], node_id[keys[b]]
                if fn == tn:
                    stats["duplicate_edges"] += 1
                    continue
                edges.append({
                    "from_node": fn, "to_node": tn,
                    "coords": seg, "length_m": length,
                    "name": attrs.get("name"),
                    "road_class": attrs.get("road_class", "unknown"),
                    "road_kind": attrs.get("road_kind", "road"),
                    "oneway": attrs.get("oneway", "no"),
                    "access_vehicle": attrs.get("access_vehicle", "unknown"),
                    "access_bicycle": attrs.get("access_bicycle", "unknown"),
                    "access_foot": attrs.get("access_foot", "unknown"),
                    "maxspeed_kmh": attrs.get("maxspeed_kmh"),
                    "surface": attrs.get("surface"),
                    "toll": attrs.get("toll"),
                    "source_feature_id": attrs.get("source_feature_id"),
                    "licence_domain": attrs.get("licence_domain", "open"),
                })
                degree[fn] += 1
                degree[tn] += 1

    stats["nodes"] = len(node_list)
    stats["edges"] = len(edges)
    stats["max_node_degree"] = max(degree.values(), default=0)
    stats["dangling_endpoints"] = sum(
        1 for i in range(len(node_list)) if degree.get(i, 0) == 1)

    # largest weakly-connected component via union-find (cheap; the SQL
    # recursive equivalent timed out on real graphs)
    parent = list(range(len(node_list)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for e in edges:
        union(e["from_node"], e["to_node"])
    comp_sizes: dict[int, int] = defaultdict(int)
    for i in range(len(node_list)):
        if degree.get(i, 0) > 0:
            comp_sizes[find(i)] += 1
    largest = max(comp_sizes.values(), default=0)
    used = sum(comp_sizes.values())
    stats["largest_component_nodes"] = largest
    stats["connected_nodes"] = used
    stats["largest_component_pct"] = round(
        largest / used * 100, 2) if used else 0.0
    return {
        "nodes": [(i, node_list[i]) for i in range(len(node_list))],
        "edges": edges,
        "stats": stats,
    }
