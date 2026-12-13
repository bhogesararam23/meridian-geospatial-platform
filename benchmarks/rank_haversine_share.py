#!/usr/bin/env python3
"""Estimate haversine share of search ranking cost (synthetic candidates)."""
from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    from meridian.search import rank

    n = 5000
    # Synthetic docs near a query point
    docs = []
    for i in range(n):
        docs.append({
            "lon": -75.5 + (i % 200) * 0.001,
            "lat": 39.7 + (i % 100) * 0.001,
            "name": f"place-{i}",
            "score_text": 1.0 / (1 + (i % 17)),
        })
    query = (-75.55, 39.75)

    # Time pure haversine loop matching rank's call pattern
    t0 = time.perf_counter()
    for d in docs:
        rank._haversine_m(query[0], query[1], d["lon"], d["lat"])
    hav_s = time.perf_counter() - t0

    # Time a trivial "rank combine" without distance
    t0 = time.perf_counter()
    scored = []
    for d in docs:
        scored.append(d["score_text"])
    scored.sort(reverse=True)
    other_s = time.perf_counter() - t0

    out = {
        "candidates": n,
        "haversine_loop_s": round(hav_s, 4),
        "text_score_sort_s": round(other_s, 4),
        "haversine_share_vs_sort": (
            round(hav_s / (hav_s + other_s), 3) if (hav_s + other_s) else None),
        "note": (
            "Synthetic; not a full rank() call. If haversine_share is high "
            "on real rankings, consider Rust FFI; otherwise retain Python."
        ),
    }
    path = ROOT / "benchmarks/results/rank_haversine_share_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
