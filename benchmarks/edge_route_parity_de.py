#!/usr/bin/env python3
"""Delaware package: Rust edge-route vs Python RoutingGraph.

Same-edge cases run on the real package graph (shortest).
Two-edge cases build an identical 3-node local topology for both sides
(fastest, so turn penalties apply consistently).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = (ROOT / "data/artifacts/routing/graph"
       / "93074ba3c727d46937b0e991b89449a257036ccd1785f9b78bcb365ee1183029.mrgpkg.json.gz")


def _binary() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return Path(env)
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _oneway_rust(ow: str) -> str:
    if ow == "yes":
        return "forward"
    if ow == "reverse":
        return "reverse"
    return "no"


def _rust_route(bin_path: str, nodes: int, edges: list, start_i: int,
                start_frac: float, goal_i: int, goal_frac: float,
                objective: str = "shortest") -> dict:
    ticket = {
        "nodes": nodes,
        "edges": edges,
        "start_edge": start_i,
        "start_frac": start_frac,
        "goal_edge": goal_i,
        "goal_frac": goal_frac,
        "objective": objective,
    }
    out = subprocess.check_output(
        [bin_path, "edge-route"],
        input=json.dumps(ticket).encode(),
        stderr=subprocess.PIPE)
    return json.loads(out)


def main() -> int:
    from meridian.routing import engine, package

    bin_path = _binary()
    if bin_path is None:
        print(json.dumps({"error": "meridian-geo binary missing"}))
        return 2
    if not PKG.is_file():
        print(json.dumps({"error": f"package missing: {PKG}"}))
        return 2

    t0 = time.perf_counter()
    meta, topo, restrictions = package.load(str(PKG))
    load_s = time.perf_counter() - t0
    g = engine.RoutingGraph.from_topology(
        topo, "car", "shortest", restrictions)

    same_cases = []
    for ei, e in enumerate(topo["edges"]):
        if float(e["length_m"]) < 50:
            continue
        if len(e.get("coords") or []) < 2:
            continue
        sf, gf = 0.2, 0.7
        start = {"edge_index": ei, "fraction": sf, "point": e["coords"][0]}
        goal = {"edge_index": ei, "fraction": gf, "point": e["coords"][-1]}
        py = g.route(start, goal)
        rust_e = [{
            "id": 1, "from": 0, "to": 1,
            "length_m": float(e["length_m"]),
            "oneway": _oneway_rust(e.get("oneway") or "unknown"),
            "road_class": e.get("road_class") or "S1400",
        }]
        ru = _rust_route(str(bin_path), 2, rust_e, 0, sf, 0, gf)
        py_cost = None if py is None else py.get("cost")
        ru_cost = ru.get("cost") if ru.get("ok") else None
        delta = None if py_cost is None or ru_cost is None else abs(py_cost - ru_cost)
        same_cases.append({
            "edge_index": ei,
            "length_m": float(e["length_m"]),
            "py": py_cost,
            "rust": ru_cost,
            "delta": delta,
            "ok": delta is not None and delta <= 1e-3,
        })
        if len(same_cases) >= 40:
            break

    adj: dict = {}
    for ei, e in enumerate(topo["edges"]):
        if float(e["length_m"]) < 30:
            continue
        for nid in (e["from_node"], e["to_node"]):
            adj.setdefault(nid, []).append(ei)

    two_cases = []
    seen = set()
    for _nid, eis in adj.items():
        if len(eis) < 2:
            continue
        a, b = eis[0], eis[1]
        key = (min(a, b), max(a, b))
        if key in seen:
            continue
        seen.add(key)
        ea, eb = topo["edges"][a], topo["edges"][b]
        shared = set([ea["from_node"], ea["to_node"]]) & set(
            [eb["from_node"], eb["to_node"]])
        if len(shared) != 1:
            continue
        ids = []
        for e in (ea, eb):
            for nid2 in (e["from_node"], e["to_node"]):
                if nid2 not in ids:
                    ids.append(nid2)
        if len(ids) != 3:
            continue
        # Local Python topology (dense node ids 0..2)
        id_to = {nid2: i for i, nid2 in enumerate(ids)}
        # from_topology expects iterable of (node_id, (lon, lat))
        local_nodes = [(i, (0.0, float(i))) for i in range(3)]
        local_edges = []
        for e in (ea, eb):
            local_edges.append({
                "edge_id": e["edge_id"],
                "from_node": id_to[e["from_node"]],
                "to_node": id_to[e["to_node"]],
                "coords": e["coords"],
                "length_m": float(e["length_m"]),
                "road_class": e.get("road_class") or "S1400",
                "road_kind": e.get("road_kind") or "road",
                "name": e.get("name"),
                "oneway": e.get("oneway") or "unknown",
                "access_vehicle": e.get("access_vehicle", "yes"),
                "access_bicycle": e.get("access_bicycle", "yes"),
                "access_foot": e.get("access_foot", "yes"),
                "maxspeed_kmh": e.get("maxspeed_kmh"),
                "surface": e.get("surface"),
                "toll": e.get("toll"),
                "source_feature_id": e.get("source_feature_id"),
                "licence_domain": e.get("licence_domain") or "open",
            })
        local_topo = {"nodes": local_nodes, "edges": local_edges}
        lg = engine.RoutingGraph.from_topology(local_topo, "car", "fastest", {})
        sf, gf = 0.5, 0.5
        start = {"edge_index": 0, "fraction": sf,
                 "point": local_edges[0]["coords"][0]}
        goal = {"edge_index": 1, "fraction": gf,
                "point": local_edges[1]["coords"][-1]}
        py = lg.route(start, goal)
        rust_edges = [{
            "id": i + 1,
            "from": id_to[e["from_node"]],
            "to": id_to[e["to_node"]],
            "length_m": float(e["length_m"]),
            "oneway": _oneway_rust(e.get("oneway") or "unknown"),
            "road_class": e.get("road_class") or "S1400",
            "maxspeed_kmh": e.get("maxspeed_kmh"),
        } for i, e in enumerate((ea, eb))]
        ru = _rust_route(str(bin_path), 3, rust_edges, 0, sf, 1, gf,
                         objective="fastest")
        py_cost = None if py is None else py.get("cost")
        ru_cost = ru.get("cost") if ru.get("ok") else None
        delta = None if py_cost is None or ru_cost is None else abs(py_cost - ru_cost)
        two_cases.append({
            "pkg_edges": [a, b],
            "py": py_cost,
            "rust": ru_cost,
            "delta": delta,
            "ok": delta is not None and delta <= 0.05,
        })
        if len(two_cases) >= 25:
            break

    same_ok = all(c["ok"] for c in same_cases) and len(same_cases) >= 10
    two_ok = (
        all(c["ok"] for c in two_cases if c["py"] is not None and c["rust"] is not None)
        and sum(1 for c in two_cases if c["ok"]) >= 5)

    out = {
        "package": str(PKG.relative_to(ROOT)).replace("\\", "/"),
        "generation_id": meta.get("generation_id"),
        "load_s": round(load_s, 3),
        "same_edge_shortest": {
            "n": len(same_cases),
            "pass": same_ok,
            "max_delta": max((c["delta"] or 0) for c in same_cases) if same_cases else None,
            "sample": same_cases[:5],
        },
        "two_edge_local_fastest": {
            "n": len(two_cases),
            "n_ok": sum(1 for c in two_cases if c["ok"]),
            "pass": two_ok,
            "max_delta": max(
                (c["delta"] or 0) for c in two_cases if c["delta"] is not None
            ) if two_cases else None,
            "sample": two_cases[:5],
        },
        "pass": same_ok and two_ok,
    }
    path = ROOT / "benchmarks/results/edge_route_parity_de_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
