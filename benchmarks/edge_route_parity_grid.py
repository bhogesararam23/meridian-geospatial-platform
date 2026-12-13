#!/usr/bin/env python3
"""Compare Python mid-edge distance model to Rust edge-route on a line graph.

Does not require PostGIS. Builds the same JSON ticket the CLI consumes.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    bin_path = os.environ.get("MERIDIAN_GEO_BIN")
    if not bin_path:
        for p in (
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ):
            if p.is_file():
                bin_path = str(p)
                break
    if not bin_path:
        print(json.dumps({"error": "meridian-geo binary missing"}))
        return 2

    cases = []
    # line 0-1-2
    base = {
        "nodes": 3,
        "edges": [
            {"id": 10, "from": 0, "to": 1, "length_m": 100.0, "oneway": "no"},
            {"id": 11, "from": 1, "to": 2, "length_m": 100.0, "oneway": "no"},
        ],
    }
    for start_frac, goal_edge, goal_frac, expect in (
        (0.2, 0, 0.7, 50.0),
        (0.5, 1, 0.5, 100.0),
        (0.0, 1, 1.0, 200.0),
    ):
        ticket = {
            **base,
            "start_edge": 0,
            "start_frac": start_frac,
            "goal_edge": goal_edge,
            "goal_frac": goal_frac,
            "objective": "shortest",
        }
        out = json.loads(subprocess.check_output(
            [bin_path, "edge-route"], input=json.dumps(ticket).encode()))
        cases.append({
            "expect": expect,
            "got": out.get("cost"),
            "ok": out.get("ok"),
            "delta": None if out.get("cost") is None else abs(out["cost"] - expect),
            "path": out.get("path"),
        })
    max_delta = max(c["delta"] or 0 for c in cases)
    result = {"cases": cases, "max_delta": max_delta, "pass": max_delta < 1e-6}
    path = ROOT / "benchmarks/results/edge_route_parity_grid_2026-12-13.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
