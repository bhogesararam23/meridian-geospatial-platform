#!/usr/bin/env python3
"""H3 vs S2 vs equirectangular-grid spatial blocking benchmark (GEO-0005 E).

Candidate-generation workload: given geometries as (lon,lat) points or
bboxes, assign blocking cells; candidate pairs = pairs sharing >=1 cell.

Measures per method x resolution:
  - index build time
  - candidate pair count (blocking reduction vs all-pairs)
  - recall@D: fraction of truly-near pairs (<= D metres, haversine)
    that share a block — the correctness floor
  - memory proxy: total cell-key entries
  - multi-resolution behavior is reported by running 3 resolutions

Deterministic fixtures (seeded): uniform global points, dense urban
clusters, elongated road-like bboxes, polygon-like bboxes, antimeridian
and polar edge cases.

Run: python benchmarks/bench_blocking.py
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

EARTH_R = 6371000.0


def hav_m(a, b):
    """Haversine distance in metres between (lon,lat) tuples."""
    lon1, lat1 = math.radians(a[0]), math.radians(a[1])
    lon2, lat2 = math.radians(b[0]), math.radians(b[1])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_R * math.asin(math.sqrt(h))


def make_fixtures(seed=42):
    rng = random.Random(seed)
    points = []
    # uniform global scatter
    for _ in range(1500):
        points.append((rng.uniform(-180, 180), rng.uniform(-85, 85)))
    # dense urban clusters (candidate explosion stress)
    for _ in range(5):
        cx, cy = rng.uniform(-170, 170), rng.uniform(-60, 60)
        for _ in range(120):
            points.append((cx + rng.gauss(0, 0.3), cy + rng.gauss(0, 0.3)))
    # micro-clusters guarantee sub-km near pairs for recall measurement
    for _ in range(8):
        cx, cy = rng.uniform(-170, 170), rng.uniform(-60, 60)
        for _ in range(60):
            points.append((cx + rng.gauss(0, 0.004), cy + rng.gauss(0, 0.004)))
    # edge cases
    points += [
        (179.9, 0.0), (-179.9, 0.0),      # antimeridian pair (~22km apart)
        (0.0, 89.5), (0.1, 89.6),         # polar
        (0.0, -89.5), (-0.1, -89.6),
    ]
    # elongated "roads": bbox cells along a line
    bboxes = []
    for _ in range(200):
        x0, y0 = rng.uniform(-180, 170), rng.uniform(-80, 80)
        length = rng.uniform(0.5, 8.0)
        ang = rng.uniform(0, math.pi)
        x1 = x0 + length * math.cos(ang)
        y1 = y0 + length * math.sin(ang)
        bboxes.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))
    # polygon-like larger bboxes
    for _ in range(100):
        x0, y0 = rng.uniform(-180, 160), rng.uniform(-75, 75)
        w, h = rng.uniform(0.5, 5.0), rng.uniform(0.5, 5.0)
        bboxes.append((x0, y0, x0 + w, y0 + h))
    return points, bboxes


# ---------------- blocking methods ----------------

def grid_cells(item, size_deg):
    """Equirectangular grid. item = (lon,lat) or (minx,miny,maxx,maxy)."""
    if len(item) == 2:
        minx = maxx = item[0]
        miny = maxy = item[1]
    else:
        minx, miny, maxx, maxy = item
    cells = set()
    for ix in range(math.floor(minx / size_deg), math.floor(maxx / size_deg) + 1):
        for iy in range(math.floor(miny / size_deg), math.floor(maxy / size_deg) + 1):
            cells.add((ix, iy))
    return cells


def h3_cells(item, res, k=1):
    import h3
    cells = set()
    if len(item) == 2:
        lats = [item[1]]
        lons = [item[0]]
    else:
        minx, miny, maxx, maxy = item
        # sample bbox perimeter + interior grid — bbox coverage without
        # polygon ops; adequate for blocking recall measurement
        step = max((maxx - minx) / 4.0, (maxy - miny) / 4.0, 1e-6)
        xs = [minx + i * step for i in range(5)]
        ys = [miny + i * step for i in range(5)]
        lats = ys + [miny, maxy] * 5
        lons = [minx] * 5 + [maxx] * 5 + xs + xs
    for lat, lon in zip(lats, lons, strict=False):
        try:
            c = h3.latlng_to_cell(lat, lon, res)
            cells.update(h3.grid_disk(c, k))
        except Exception:  # noqa: S110 — invalid coords are skipped in benchmarks
            pass
    return cells


def s2_cells(item, level):
    import s2sphere
    cells = set()
    if len(item) == 2:
        lats = [item[1]]
        lons = [item[0]]
    else:
        minx, miny, maxx, maxy = item
        step = max((maxx - minx) / 4.0, (maxy - miny) / 4.0, 1e-6)
        xs = [minx + i * step for i in range(5)]
        ys = [miny + i * step for i in range(5)]
        lats = ys + [miny, maxy] * 5
        lons = [minx] * 5 + [maxx] * 5 + xs + xs
    for lat, lon in zip(lats, lons, strict=False):
        try:
            ll = s2sphere.LatLng.from_degrees(lat, lon)
            cid = s2sphere.CellId.from_lat_lng(ll).parent(level)
            cells.add(cid.to_token())
            # neighbor ring for boundary safety
            for nb in cid.get_edge_neighbors():
                cells.add(nb.parent(level).to_token())
        except Exception:  # noqa: S110 — invalid cells are skipped in benchmarks
            pass
    return cells


def run_method(name, cell_fn, items, near_pairs_fn=None):
    t0 = time.perf_counter()
    keys = [cell_fn(it) for it in items]
    build_s = time.perf_counter() - t0
    # index: cell -> item ids
    index = {}
    entries = 0
    for i, ks in enumerate(keys):
        entries += len(ks)
        for k in ks:
            index.setdefault(k, []).append(i)
    # candidate pairs
    pairs = set()
    for ids_ in index.values():
        for a_i in range(len(ids_)):
            for b_i in range(a_i + 1, len(ids_)):
                pairs.add((ids_[a_i], ids_[b_i]))
    return {"method": name, "build_s": round(build_s, 4),
            "cell_entries": entries, "candidate_pairs": len(pairs),
            "keys": keys}


def recall_at(items_pts, keys, dist_m, items_is_point):
    """Fraction of true near pairs sharing a block."""
    n = len(items_pts)
    # brute-force near pairs (only feasible at this scale ~2k -> subsample)
    near = set()
    step = max(1, n // 1200)
    sample = list(range(0, n, step))
    for i in range(len(sample)):
        for j in range(i + 1, len(sample)):
            a, b = sample[i], sample[j]
            if hav_m(items_pts[a], items_pts[b]) <= dist_m:
                near.add((a, b))
    keysets = [set(k) for k in keys]
    hit = sum(1 for a, b in near if keysets[a] & keysets[b])
    return {"near_pairs_sampled": len(near),
            "recall": round(hit / len(near), 4) if near else None}


def main():
    points, bboxes = make_fixtures()
    items = points + bboxes
    pts_for_recall = points  # recall measured on point subset
    results = {"fixtures": {"points": len(points), "bboxes": len(bboxes),
                            "total_items": len(items)}, "methods": []}

    DIST_M = 2000.0  # 2km candidate-generation radius

    configs = [
        ("grid_0.25deg", lambda it: grid_cells(it, 0.25)),
        ("grid_1deg", lambda it: grid_cells(it, 1.0)),
        ("grid_4deg", lambda it: grid_cells(it, 4.0)),
        ("h3_res7_k1", lambda it: h3_cells(it, 7, k=1)),
        ("h3_res8_k1", lambda it: h3_cells(it, 8, k=1)),
        ("h3_res9_k1", lambda it: h3_cells(it, 9, k=1)),
        ("s2_level13", lambda it: s2_cells(it, 13)),
        ("s2_level15", lambda it: s2_cells(it, 15)),
    ]
    for name, fn in configs:
        r = run_method(name, fn, items)
        # recall only over point items using their own keys
        r_point_keys = [fn(p) for p in pts_for_recall]
        r["recall"] = recall_at(pts_for_recall, r_point_keys, DIST_M, True)
        # candidate pairs for point-only subset
        idx = {}
        for i, ks in enumerate(r_point_keys):
            for k in ks:
                idx.setdefault(k, []).append(i)
        pp = set()
        for ids_ in idx.values():
            for a in range(len(ids_)):
                for b in range(a + 1, len(ids_)):
                    pp.add((ids_[a], ids_[b]))
        r["point_candidate_pairs"] = len(pp)
        r["point_all_pairs"] = len(pts_for_recall) * (len(pts_for_recall) - 1) // 2
        results["methods"].append(r)
        print(f"{name:16s} build={r['build_s']:7.3f}s "
              f"entries={r['cell_entries']:7d} pairs={r['candidate_pairs']:8d} "
              f"recall={r['recall']['recall']} near={r['recall']['near_pairs_sampled']}")

    out = ROOT / "benchmarks" / "results" / "blocking_bench.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    slim = {k: v for k, v in results.items()}
    for m in slim["methods"]:
        m.pop("keys", None)
    out.write_text(json.dumps(slim, indent=2), encoding="utf-8")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
