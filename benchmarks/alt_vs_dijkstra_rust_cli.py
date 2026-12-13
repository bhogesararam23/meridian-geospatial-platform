"""Time Rust Digraph uni/bi/ALT via meridian-geo ``dijkstra`` CLI.

Requires a built meridian-geo binary. Writes machine-readable JSON.
Never fabricates timings.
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


def _rust_mode(bin_path: Path, payload: dict) -> dict:
    raw = json.dumps(payload).encode()
    t0 = time.perf_counter()
    proc = subprocess.run(
        [str(bin_path), "dijkstra"],
        input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    wall = time.perf_counter() - t0
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.decode("utf-8", "replace")[:300],
                "wall_s": wall}
    out = json.loads(proc.stdout.decode("utf-8"))
    out["wall_s"] = wall
    return out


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
        "skipped": bin_path is None,
        "modes": {},
    }
    if bin_path is not None:
        base = {
            "nodes": n, "edges": edges, "source": s, "target": t,
        }
        for mode in ("uni", "bi", "alt"):
            payload = dict(base, mode=mode)
            if mode == "alt":
                payload["landmarks"] = 4
                payload["seed"] = 0
            doc["modes"][mode] = _rust_mode(bin_path, payload)
        # Cost parity check
        costs = [doc["modes"][m].get("cost") for m in ("uni", "bi", "alt")
                 if doc["modes"][m].get("ok")]
        doc["cost_parity"] = (
            len(costs) == 3 and all(abs(c - cost) < 1e-9 for c in costs)
        )
        doc["rust_cli_timed"] = True
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"alt_vs_dijkstra_rust_cli_{side}_2026-12-13.json"
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    print(json.dumps({"wrote": str(path), **{k: doc[k] for k in doc
          if k != "modes"}}, indent=2, sort_keys=True))
    print(json.dumps({"modes": {
        m: {k: v.get(k) for k in ("ok", "cost", "elapsed_s", "wall_s")}
        for m, v in doc.get("modes", {}).items()
    }}, indent=2))
    return 0 if doc.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
