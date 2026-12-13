"""Cross-quadrant vs same-quadrant shortest-path costs on DE mrgbin (Python Digraph).

Loads MRGBIN01 edges into an adjacency list and runs Dijkstra for a few
OD pairs selected by geographic quadrant. Local artifacts required.
Never fabricates route costs.
"""
from __future__ import annotations

import json
import struct
import sys
import time
from heapq import heappop, heappush
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition import node_quadrant  # noqa: E402

GRAPH = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"
NODES = ROOT / "data/artifacts/routing/graph/de_active.mrgbin.nodes.json"
OUT = ROOT / "benchmarks/results/de_partition_crosscut_routes_2026-12-13.json"


def _load(path: Path):
    data = path.read_bytes()
    if data[:8] != b"MRGBIN01":
        raise ValueError("not MRGBIN01")
    n_nodes, n_edges = struct.unpack_from("<II", data, 8)
    off = 16
    adj = [[] for _ in range(n_nodes)]
    for _ in range(n_edges):
        _eid, u, v, length = struct.unpack_from("<QIId", data, off)
        off += 24
        oneway = data[off]
        off += 4
        off += 16  # road_class + maxspeed
        # MRGBIN01: 0=both, 1=forward, 2=reverse
        if oneway == 0:
            adj[u].append((v, length))
            adj[v].append((u, length))
        elif oneway == 1:
            adj[u].append((v, length))
        elif oneway == 2:
            adj[v].append((u, length))
        else:
            adj[u].append((v, length))
            adj[v].append((u, length))
    return n_nodes, adj


def _dijkstra(adj, s, t):
    n = len(adj)
    dist = [float("inf")] * n
    dist[s] = 0.0
    heap = [(0.0, s)]
    while heap:
        d, u = heappop(heap)
        if d > dist[u]:
            continue
        if u == t:
            return d
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heappush(heap, (nd, v))
    return None


def _pick(coords, mid_lon, mid_lat, per_q=3):
    buckets = {0: [], 1: [], 2: [], 3: []}
    for i, (lon, lat) in enumerate(coords):
        q = node_quadrant(lon, lat, mid_lon, mid_lat)
        if len(buckets[q]) < per_q:
            buckets[q].append(i)
        if all(len(v) >= per_q for v in buckets.values()):
            break
    return buckets


def main() -> int:
    if not GRAPH.is_file() or not NODES.is_file():
        print(json.dumps({"ok": False, "skipped": True,
                          "reason": "DE artifacts missing"}))
        return 0
    coords = json.loads(NODES.read_text(encoding="utf-8"))["nodes"]
    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    mid_lon = (min(lons) + max(lons)) / 2.0
    mid_lat = (min(lats) + max(lats)) / 2.0
    buckets = _pick(coords, mid_lon, mid_lat)
    t0 = time.perf_counter()
    n_nodes, adj = _load(GRAPH)
    load_s = time.perf_counter() - t0
    routes = []
    # same-quadrant (prefer SW=0 which is populated)
    for q, ids in buckets.items():
        if len(ids) >= 2:
            s, t = ids[0], ids[1]
            t1 = time.perf_counter()
            cost = _dijkstra(adj, s, t)
            routes.append({
                "kind": "same", "quadrant": q, "s": s, "t": t,
                "cost_m": cost, "elapsed_s": time.perf_counter() - t1,
            })
            break
    # cross-quadrant: largest buckets
    ranked = sorted(buckets.items(), key=lambda kv: -len(kv[1]))
    if len(ranked) >= 2 and ranked[0][1] and ranked[1][1]:
        s, t = ranked[0][1][0], ranked[1][1][0]
        t1 = time.perf_counter()
        cost = _dijkstra(adj, s, t)
        routes.append({
            "kind": "cross",
            "sq": ranked[0][0], "tq": ranked[1][0],
            "s": s, "t": t,
            "cost_m": cost, "elapsed_s": time.perf_counter() - t1,
        })
    same = next((r for r in routes if r["kind"] == "same"), None)
    cross = next((r for r in routes if r["kind"] == "cross"), None)
    stretch = None
    if same and cross and same["cost_m"] and cross["cost_m"] and same["cost_m"] > 0:
        stretch = cross["cost_m"] / same["cost_m"]
    doc = {
        "ok": all(r.get("cost_m") is not None for r in routes),
        "nodes": n_nodes,
        "load_s": load_s,
        "mid_lon": mid_lon,
        "mid_lat": mid_lat,
        "quadrant_samples": {str(k): v for k, v in buckets.items()},
        "routes": routes,
        "cross_over_same_stretch": stretch,
        "note": (
            "Undirected expansion for oneway=0 (DE TIGER unknown→both). "
            "Stretch is illustrative (different OD lengths), not a cut penalty."
        ),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(json.dumps({
        "wrote": str(OUT),
        "ok": doc["ok"],
        "load_s": load_s,
        "routes": routes,
        "cross_over_same_stretch": stretch,
    }, indent=2, sort_keys=True))
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
