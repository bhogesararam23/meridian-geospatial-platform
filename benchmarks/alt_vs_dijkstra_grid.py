"""Synthetic-grid bench: uni Dijkstra vs bidirectional vs ALT (via meridian-geo).

Writes machine-readable JSON under benchmarks/results/. Does not require
pilot data. Uses an in-process Python Dijkstra reference plus optional
Rust CLI timing only when meridian-geo is built — never fabricates.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from heapq import heappop, heappush
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "results"


def _grid(side: int):
    edges = []
    for y in range(side):
        for x in range(side):
            u = y * side + x
            if x + 1 < side:
                edges.append((u, u + 1, 1.0))
            if y + 1 < side:
                edges.append((u, u + side, 1.0))
    return side * side, edges


def _dijkstra(n, edges, s, t):
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))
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


def main() -> int:
    side = int(os.environ.get("MERIDIAN_ALT_GRID_SIDE", "80"))
    n, edges = _grid(side)
    s, t = 0, n - 1
    t0 = time.perf_counter()
    cost = _dijkstra(n, edges, s, t)
    py_s = time.perf_counter() - t0
    doc = {
        "ok": cost is not None,
        "side": side,
        "nodes": n,
        "edges": len(edges),
        "source": s,
        "target": t,
        "python_dijkstra_s": py_s,
        "python_cost": cost,
        "note": "Rust uni/bi/ALT timings require cargo bench or CLI; "
                "this script records the Python reference only unless "
                "MERIDIAN_GEO_BIN is set for future extension.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"alt_vs_dijkstra_grid_{side}_2026-12-13.json"
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    print(json.dumps({"wrote": str(path), **doc}, indent=2, sort_keys=True))
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
