#!/usr/bin/env python3
"""Full-graph Delaware OD: Python OfflineRoutingService vs Rust mrgbin.

Uses the six pairs from route_parity_matrix_de (shortest objective).
Requires exported ``.mrgbin`` (built by ``export_mrgbin.py``).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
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


def _binary() -> Path | None:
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


def main() -> int:
    from meridian.routing import costing
    from meridian.routing.offline import OfflineRoutingService
    from benchmarks.export_mrgbin import export

    bin_path = _binary()
    if bin_path is None:
        print(json.dumps({"error": "meridian-geo missing"}))
        return 2
    if not PKG.is_file():
        print(json.dumps({"error": "package missing"}))
        return 2

    if not BIN_GRAPH.is_file():
        export(PKG, BIN_GRAPH)

    t0 = time.perf_counter()
    svc = OfflineRoutingService(str(PKG))
    load_s = time.perf_counter() - t0
    g = svc._graph("car", "shortest")

    # Python mixes turn_penalty_s into shortest (metres + seconds). Zero it
    # for distance parity against Rust shortest (restrictions still apply).
    orig_pen = costing.turn_penalty_s
    costing.turn_penalty_s = lambda _profile: 0.0

    rows = []
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            for lon1, lat1, lon2, lat2 in PAIRS:
                s = svc._snap_one(lon1, lat1)
                t = svc._snap_one(lon2, lat2)
                if s is None or t is None:
                    rows.append({"error": "snap_failed", "from": [lon1, lat1],
                                 "to": [lon2, lat2]})
                    continue
                start = {"edge_index": s["pkg_index"], "fraction": s["fraction"],
                         "point": s["point"]}
                goal = {"edge_index": t["pkg_index"], "fraction": t["fraction"],
                        "point": t["point"]}
                t_py = time.perf_counter()
                py = g.route(start, goal)
                py_s = time.perf_counter() - t_py
                py_cost = None if py is None else py.get("cost")

                qpath = td / "q.json"
                qpath.write_text(json.dumps({
                    "start_edge": s["pkg_index"],
                    "start_frac": s["fraction"],
                    "goal_edge": t["pkg_index"],
                    "goal_frac": t["fraction"],
                    "objective": "shortest",
                }), encoding="utf-8")
                t_ru = time.perf_counter()
                out = subprocess.check_output(
                    [str(bin_path), "edge-route-bin",
                     "--graph", str(BIN_GRAPH), "--query", str(qpath)],
                    stderr=subprocess.PIPE)
                ru_s = time.perf_counter() - t_ru
                ru = json.loads(out)
                ru_cost = ru.get("cost") if ru.get("ok") else None
                delta = None if py_cost is None or ru_cost is None else abs(
                    py_cost - ru_cost)
                rows.append({
                    "from": [lon1, lat1], "to": [lon2, lat2],
                    "snap_edges": [s["pkg_index"], t["pkg_index"]],
                    "py_m": py_cost, "rust_m": ru_cost, "delta_m": delta,
                    "py_s": round(py_s, 4), "rust_s": round(ru_s, 4),
                    "ok": delta is not None and delta <= 25.0,
                })
    finally:
        costing.turn_penalty_s = orig_pen

    ok_rows = [r for r in rows if r.get("ok")]
    out = {
        "generation_id": svc.generation_id,
        "load_s": round(load_s, 3),
        "mrgbin_bytes": BIN_GRAPH.stat().st_size if BIN_GRAPH.is_file() else None,
        "pairs": len(rows),
        "n_ok": len(ok_rows),
        "max_delta_m": max((r.get("delta_m") or 0) for r in rows) if rows else None,
        "pass": len(ok_rows) == len(PAIRS),
        "rows": rows,
        "note": (
            "Shortest with Python turn_penalty_s patched to 0 for metre parity. "
            "Threshold 25 m. Rust still lacks turn-restriction encoding."
        ),
    }
    path = ROOT / "benchmarks/results/edge_route_parity_de_corridor_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
