"""Same-OD full-graph vs border-overlay stitch on DE mrgbin.

Measures whether the contracted border protocol recovers full Dijkstra
costs on cross-partition pairs. Local DE artifacts required.
Never fabricates route costs or invents directionality.
"""
from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition import (  # noqa: E402
    compare_full_vs_stitched,
    node_quadrant,
)

GRAPH = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"
NODES = ROOT / "data/artifacts/routing/graph/de_active.mrgbin.nodes.json"
OUT = ROOT / "benchmarks/results/de_partition_stitch_parity_2026-12-13.json"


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
        off += 16
        if oneway == 1:
            adj[u].append((v, length))
        elif oneway == 2:
            adj[v].append((u, length))
        else:
            adj[u].append((v, length))
            adj[v].append((u, length))
    return n_nodes, adj


def _sample_pairs(coords, mid_lon, mid_lat, *, same=4, cross=8):
    buckets: dict[int, list[int]] = {0: [], 1: [], 2: [], 3: []}
    for i, (lon, lat) in enumerate(coords):
        q = node_quadrant(lon, lat, mid_lon, mid_lat)
        if len(buckets[q]) < 12:
            buckets[q].append(i)
        if all(len(v) >= 12 for v in buckets.values() if True):
            # stop early once SW/SE/NW have enough; NE may stay tiny
            if len(buckets[0]) >= 12 and len(buckets[1]) >= 12 and len(buckets[2]) >= 12:
                break
    pairs: list[tuple[int, int]] = []
    for _q, ids in buckets.items():
        if len(ids) >= 2 and same > 0:
            pairs.append((ids[0], ids[1]))
            same -= 1
            if len(ids) >= 4 and same > 0:
                pairs.append((ids[2], ids[3]))
                same -= 1
    ranked = sorted(buckets.items(), key=lambda kv: -len(kv[1]))
    for i in range(len(ranked)):
        for j in range(i + 1, len(ranked)):
            if cross <= 0:
                break
            a, b = ranked[i][1], ranked[j][1]
            if a and b:
                pairs.append((a[0], b[min(1, len(b) - 1)]))
                cross -= 1
                if cross > 0 and len(a) > 2 and len(b) > 2:
                    pairs.append((a[2], b[2]))
                    cross -= 1
    return pairs, buckets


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
    partitions = [
        node_quadrant(lon, lat, mid_lon, mid_lat) for lon, lat in coords
    ]
    pairs, buckets = _sample_pairs(coords, mid_lon, mid_lat)
    t0 = time.perf_counter()
    n_nodes, adj = _load(GRAPH)
    load_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    rep = compare_full_vs_stitched(adj, partitions, pairs)
    cmp_s = time.perf_counter() - t1
    doc = {
        **rep,
        "nodes": n_nodes,
        "load_s": load_s,
        "compare_s": cmp_s,
        "mid_lon": mid_lon,
        "mid_lat": mid_lat,
        "quadrant_samples": {str(k): v for k, v in buckets.items()},
        "pair_count": len(pairs),
        "note_extra": (
            "Undirected expansion for oneway=0 (DE TIGER unknown→both). "
            "Stitch uses border overlay contraction; equal==pair_count is "
            "the success criterion for this protocol."
        ),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    summary = {
        "wrote": str(OUT),
        "ok": doc["ok"],
        "load_s": load_s,
        "compare_s": cmp_s,
        "equal": doc["equal"],
        "stitched_worse": doc["stitched_worse"],
        "stitched_better": doc["stitched_better"],
        "missing": doc["missing"],
        "border_nodes": doc["border_nodes"],
        "border_edges": doc["border_edges"],
        "pairs": len(pairs),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
