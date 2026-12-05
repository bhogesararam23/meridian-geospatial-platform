#!/usr/bin/env python3
"""GEO-0011 M9-H: measure alternative routes on a real road network.

Builds the routing graph in memory from a TIGER roads zip (no DB), draws
seeded random origin/destination pairs, and records how often alternatives
exist, their stretch / overlap, and latency. All figures are for THIS network
under THIS cost model (road-class speed estimates, directions unknown).
"""
import argparse
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p / 100 * len(xs)))] if xs else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", action="append",
                    help="TIGER roads zip (repeat to merge counties into one region)")
    ap.add_argument("--pairs", type=int, default=300)
    ap.add_argument("--min-km", type=float, default=3.0)
    ap.add_argument("--max-km", type=float, default=20.0)
    ap.add_argument("--seed", type=int, default=9)
    ap.add_argument("--out", default="benchmarks/results/routing_alternatives_m9.json")
    a = ap.parse_args()
    from meridian.routing import alternatives as alt, engine, network, service, tiger

    import hashlib
    zips = a.zip or ["data/roadpilot/tl_2025_10003_roads.zip"]
    t0 = time.time()
    feats, shas = [], []
    for z in zips:
        data = Path(z).read_bytes()
        shas.append(hashlib.sha256(data).hexdigest())
        f, _meta = tiger.read_tiger_roads(data)
        feats += f
    topo = network.build_topology(feats)
    g = engine.RoutingGraph.from_topology(topo, "car")
    build_s = time.time() - t0
    n_e = len(g.edges)
    rnd = random.Random(a.seed)
    rows, tries = [], 0
    while len(rows) < a.pairs and tries < a.pairs * 50:
        tries += 1
        i, j = rnd.randrange(n_e), rnd.randrange(n_e)
        ci, cj = g.edges[i]["coords"][0], g.edges[j]["coords"][0]
        d = network._hav_m(ci, cj) / 1000
        if not (a.min_km <= d <= a.max_km):
            continue
        s = {"edge_index": i, "fraction": 0.5, "point": ci}
        e = {"edge_index": j, "fraction": 0.5, "point": cj}
        t = time.time()
        best = g.route(s, e)
        t_best = time.time() - t
        if best is None or "error" in best:
            rows.append({"reachable": False})
            continue
        t = time.time()
        res = alt.find_alternatives(g, s, e, 2)
        t_all = time.time() - t
        rows.append({"reachable": True, "km_straight": round(d, 2),
                     "best_s": round(g.path_cost(best), 1),
                     "n_alt": len(res["alternatives"]),
                     "searches": res["searches"],
                     "stretch": [round(x["stretch"], 3) for x in res["alternatives"]],
                     "share": [round(x["shared_fraction"], 3) for x in res["alternatives"]],
                     "t_best_ms": round(t_best * 1000, 1),
                     "t_total_ms": round(t_all * 1000, 1)})
    ok = [r for r in rows if r["reachable"]]
    stretches = [x for r in ok for x in r["stretch"]]
    shares = [x for r in ok for x in r["share"]]
    tt = [r["t_total_ms"] for r in ok]
    tb = [r["t_best_ms"] for r in ok]
    summ = {
        "network": {"zips": zips, "zip_sha256": shas,
                    "features": len(feats), "nodes": len(g.nodes), "edges": n_e,
                    "build_seconds": round(build_s, 1)},
        "method": {"seed": a.seed, "pairs_requested": a.pairs, "straight_km": [a.min_km, a.max_km],
                   "alternatives_requested": 2, "max_stretch": alt.DEFAULT_MAX_STRETCH,
                   "max_share": alt.DEFAULT_MAX_SHARE, "penalty": alt.DEFAULT_PENALTY,
                   "max_iter": alt.DEFAULT_MAX_ITER},
        "pairs": len(rows), "reachable": len(ok),
        "with_ge1_alt": sum(1 for r in ok if r["n_alt"] >= 1),
        "with_2_alt": sum(1 for r in ok if r["n_alt"] >= 2),
        "stretch": {"p50": pct(stretches, 50), "p90": pct(stretches, 90), "max": max(stretches, default=None)},
        "shared_fraction": {"p50": pct(shares, 50), "p90": pct(shares, 90), "max": max(shares, default=None)},
        "latency_ms": {"best_p50": pct(tb, 50), "best_p95": pct(tb, 95),
                       "with_alternatives_p50": pct(tt, 50), "with_alternatives_p95": pct(tt, 95)},
        "searches_per_query_mean": round(statistics.mean(r["searches"] for r in ok), 2) if ok else None,
    }
    Path(a.out).write_text(json.dumps({"summary": summ, "rows": rows}, indent=1))
    print(json.dumps(summ, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
