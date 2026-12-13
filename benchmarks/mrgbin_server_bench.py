#!/usr/bin/env python3
"""Compare cold edge-route-bin vs warm edge-route-bin-server on DE mrgbin."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN_GRAPH = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"
QUERIES = [
    {"start_edge": 87061, "start_frac": 0.5, "goal_edge": 6138,
     "goal_frac": 0.5, "objective": "shortest"},
    {"start_edge": 87061, "start_frac": 0.5, "goal_edge": 127007,
     "goal_frac": 0.5, "objective": "shortest"},
    {"start_edge": 87061, "start_frac": 0.5, "goal_edge": 120405,
     "goal_frac": 0.5, "objective": "shortest"},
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
    bin_path = _binary()
    if bin_path is None or not BIN_GRAPH.is_file():
        print(json.dumps({"error": "binary or mrgbin missing"}))
        return 2

    cold = []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for i, q in enumerate(QUERIES):
            qp = td / f"q{i}.json"
            qp.write_text(json.dumps(q), encoding="utf-8")
            t0 = time.perf_counter()
            subprocess.check_output(
                [str(bin_path), "edge-route-bin", "--graph", str(BIN_GRAPH),
                 "--query", str(qp)])
            cold.append(time.perf_counter() - t0)

    payload = "".join(json.dumps(q) + "\n" for q in QUERIES) + "quit\n"
    t0 = time.perf_counter()
    proc = subprocess.Popen(
        [str(bin_path), "edge-route-bin-server", "--graph", str(BIN_GRAPH)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True)
    out, _ = proc.communicate(payload, timeout=120)
    wall = time.perf_counter() - t0
    lines = [json.loads(ln) for ln in out.splitlines() if ln.strip()]
    assert lines[0].get("ready")
    answers = lines[1:1 + len(QUERIES)]
    assert all(a.get("ok") for a in answers)

    result = {
        "mrgbin_bytes": BIN_GRAPH.stat().st_size,
        "queries": len(QUERIES),
        "cold_per_query_s": [round(x, 4) for x in cold],
        "cold_total_s": round(sum(cold), 4),
        "cold_mean_s": round(sum(cold) / len(cold), 4),
        "warm_server_wall_s": round(wall, 4),
        "warm_server_mean_s": round(wall / len(QUERIES), 4),
        "speedup_total": round(sum(cold) / wall, 2) if wall > 0 else None,
        "note": (
            "Warm wall includes one graph load + N routes; cold is N full "
            "process+load+route cycles."
        ),
    }
    path = ROOT / "benchmarks/results/mrgbin_server_bench_2026-12-13.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
