"""Time Rust Digraph path modes via meridian-geo when a release binary exists.

Skips (exit 0 with skipped=true) if MERIDIAN_GEO_BIN / release binary is
absent. Never fabricates timings. Synthetic grid edges written as JSON for
a future CLI hook; currently records Python reference + binary presence.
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


def _geo_bin() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return Path(env)
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _grid(side: int):
    edges = []
    for y in range(side):
        for x in range(side):
            u = y * side + x
            if x + 1 < side:
                edges.append([u, u + 1, 1.0])
            if y + 1 < side:
                edges.append([u, u + side, 1.0])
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
    side = int(os.environ.get("MERIDIAN_ALT_GRID_SIDE", "40"))
    n, edges = _grid(side)
    s, t = 0, n - 1
    t0 = time.perf_counter()
    cost = _dijkstra(n, edges, s, t)
    py_s = time.perf_counter() - t0
    bin_path = _geo_bin()
    doc = {
        "ok": cost is not None,
        "side": side,
        "nodes": n,
        "edges": len(edges),
        "python_cost": cost,
        "python_dijkstra_s": py_s,
        "meridian_geo_bin": str(bin_path) if bin_path else None,
        "rust_cli_timed": False,
        "skipped": bin_path is None,
        "note": (
            "Rust engine::route_nodes_* are library APIs; CLI OD timing "
            "deferred until a digraph-route subcommand exists. Binary "
            "presence recorded for ops."
        ),
    }
    if bin_path is not None:
        try:
            ver = subprocess.check_output(
                [str(bin_path), "--help"], text=True, stderr=subprocess.STDOUT,
                timeout=10)
            doc["binary_help_ok"] = "Usage" in ver or "usage" in ver.lower() or len(ver) > 0
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            doc["binary_help_ok"] = False
            doc["binary_error"] = str(e)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"alt_vs_dijkstra_rust_cli_{side}_2026-12-13.json"
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    print(json.dumps({"wrote": str(path), **doc}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
