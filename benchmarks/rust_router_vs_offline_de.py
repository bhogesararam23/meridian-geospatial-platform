#!/usr/bin/env python3
"""Warm MrgbinRouter vs Python OfflineRoutingService on DE OD pairs."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PKG = (ROOT / "data/artifacts/routing/graph"
       / "93074ba3c727d46937b0e991b89449a257036ccd1785f9b78bcb365ee1183029.mrgpkg.json.gz")
BIN_GRAPH = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"
PAIRS = [
    (-75.55, 39.75, -75.52, 39.16),
    (-75.55, 39.75, -75.57, 39.45),
    (-75.55, 39.75, -75.60, 39.70),
    (-75.52, 39.16, -75.57, 39.45),
    (-75.52, 39.16, -75.60, 39.70),
    (-75.57, 39.45, -75.60, 39.70),
]


def main() -> int:
    from meridian.routing.offline import OfflineRoutingService
    from meridian.routing.rust_router import MrgbinRouter
    from benchmarks.export_mrgbin import export

    if not PKG.is_file():
        print(json.dumps({"error": "package missing"}))
        return 2
    if not BIN_GRAPH.is_file():
        export(PKG, BIN_GRAPH)

    t0 = time.perf_counter()
    svc = OfflineRoutingService(str(PKG))
    py_load = time.perf_counter() - t0
    g = svc._graph("car", "shortest")

    snaps = []
    for lon1, lat1, lon2, lat2 in PAIRS:
        s = svc._snap_one(lon1, lat1)
        t = svc._snap_one(lon2, lat2)
        snaps.append((s, t, (lon1, lat1, lon2, lat2)))

    py_times = []
    py_costs = []
    for s, t, _ in snaps:
        start = {"edge_index": s["pkg_index"], "fraction": s["fraction"],
                 "point": s["point"]}
        goal = {"edge_index": t["pkg_index"], "fraction": t["fraction"],
                "point": t["point"]}
        t0 = time.perf_counter()
        r = g.route(start, goal)
        py_times.append(time.perf_counter() - t0)
        py_costs.append(None if r is None else r["cost"])

    t0 = time.perf_counter()
    with MrgbinRouter(BIN_GRAPH) as rr:
        rust_load = time.perf_counter() - t0
        ru_times = []
        ru_costs = []
        for s, t, _ in snaps:
            t0 = time.perf_counter()
            r = rr.route(start_edge=s["pkg_index"], start_frac=s["fraction"],
                         goal_edge=t["pkg_index"], goal_frac=t["fraction"],
                         objective="shortest")
            ru_times.append(time.perf_counter() - t0)
            ru_costs.append(r.get("cost") if r.get("ok") else None)

    deltas = [abs(a - b) for a, b in zip(py_costs, ru_costs, strict=False)
              if a is not None and b is not None]
    out = {
        "pairs": len(PAIRS),
        "py_load_s": round(py_load, 3),
        "rust_server_ready_s": round(rust_load, 3),
        "py_route_mean_s": round(sum(py_times) / len(py_times), 4),
        "rust_route_mean_s": round(sum(ru_times) / len(ru_times), 4),
        "py_route_total_s": round(sum(py_times), 4),
        "rust_route_total_s": round(sum(ru_times), 4),
        "max_delta_m": max(deltas) if deltas else None,
        "parity_ok": bool(deltas) and max(deltas) <= 1e-6,
        "py_times_s": [round(x, 4) for x in py_times],
        "rust_times_s": [round(x, 4) for x in ru_times],
    }
    path = ROOT / "benchmarks/results/rust_router_vs_offline_de_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["parity_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
