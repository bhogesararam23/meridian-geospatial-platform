"""GEO-0006 / M4 benchmarks — tile pipeline + serving latency.

Run with the dev PostGIS up and the tile server on :8787:

    MERIDIAN_PG_PASSWORD=dev-local-only MERIDIAN_PG_PORT=55432 \
        python benchmarks/bench_m4.py

Measures (all wall-clock, this workstation — NOT planet-scale claims):
  1. geometry preparation throughput (prepare_feature per feature)
  2. per-zoom clip+simplify+quantize cost on real NE features
  3. PMTiles archive HTTP range latency (header, directory, tile reads)
  4. dynamic MVT endpoint latency (release-pinned ST_AsMVT)

Renderer decode timings are measured separately in Node:
    cd renderer && node benchmarks/decode_bench.mjs
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 127.0.0.1 not localhost: 'localhost' resolves ::1 first on Windows and
# each request pays a ~2s failed-connect timeout before IPv4 fallback
API = os.environ.get("MERIDIAN_TILE_API", "http://127.0.0.1:8787")


# localhost benchmarks must not traverse the system proxy (Windows
# registry proxy adds ~2s per request through urllib)
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http(url: str, headers: dict | None = None) -> tuple[float, int, bytes]:
    t0 = time.perf_counter()
    req = urllib.request.Request(url, headers=headers or {})  # noqa: S310 — localhost benchmark URL
    try:
        with _opener.open(req, timeout=30) as r:  # noqa: S310 — localhost benchmark URL
            data = r.read()
            return (time.perf_counter() - t0) * 1000, r.status, data
    except urllib.error.HTTPError as e:
        if e.code == 304:   # conditional GET hit — still a success path
            return (time.perf_counter() - t0) * 1000, 304, b""
        raise


def bench_projection_vectorised():
    """Micro-benchmark: vectorised vs per-vertex projection (#33)."""
    import math
    import pyproj
    from shapely import transform as shp_coord_transform
    from shapely.geometry import Polygon
    from shapely.ops import transform as ops_transform

    from meridian.tile.matrix import WEBMERC

    t = pyproj.Transformer.from_crs(
        WEBMERC.lonlat_crs, WEBMERC.proj_crs, always_xy=True)
    ring = [(math.cos(i / 100) * 10 + 8, math.sin(i / 100) * 5 + 46)
            for i in range(20_000)]
    ring.append(ring[0])
    g = Polygon(ring)

    def per_vertex(x, y, z=None):
        xx, yy = t.transform(x, y)
        return (xx, yy) if z is None else (xx, yy, z)

    # warm pyproj
    ops_transform(per_vertex, g)
    shp_coord_transform(g, t.transform, interleaved=False)

    n = 5
    t0 = time.perf_counter()
    for _ in range(n):
        ops_transform(per_vertex, g)
    per_vertex_ms = (time.perf_counter() - t0) * 1000 / n
    t0 = time.perf_counter()
    for _ in range(n):
        shp_coord_transform(g, t.transform, interleaved=False)
    vector_ms = (time.perf_counter() - t0) * 1000 / n
    print(f"  projection 20k-vertex polygon: per-vertex={per_vertex_ms:.1f} ms"
          f", vectorised={vector_ms:.1f} ms"
          f" ({per_vertex_ms / max(vector_ms, 0.001):.1f}x)")
    return {"per_vertex_ms": per_vertex_ms, "vectorised_ms": vector_ms,
            "vertices": 20_000}


def bench_geometry(conn):
    from meridian.tile.engine import TileBuildService
    from meridian.tile import geom as tgeom
    from meridian.tile.matrix import MATRICES

    svc = TileBuildService(conn)
    row = conn.execute(
        "SELECT release_id FROM releases WHERE release_key=%s",
        ("rel-m4-ne-admin0-0001",)).fetchone()
    if not row:
        print("bench_geometry: pilot release absent — skipped")
        return None
    _, feats = svc._release_features(str(row[0]))
    matrix = MATRICES["webmerc"]

    t0 = time.perf_counter()
    prepared = []
    for f in feats:
        pf = tgeom.prepare_feature(f, matrix)
        if pf is not None and not pf.excluded:
            prepared.append(pf)
    prep_ms = (time.perf_counter() - t0) * 1000

    # per-zoom clip+quantize on a sample of features
    sample = prepared[:60]
    for z in (0, 3, 5):
        t0 = time.perf_counter()
        n = 0
        for pf in sample:
            for x, y in svc._tiles_for_feature(pf, matrix, z) or ():
                c = tgeom.clip_to_tile(pf.geom_proj, matrix, z, x, y)
                if c is None or c.is_empty:
                    continue
                s = tgeom.simplify_for_zoom(c, matrix, z)
                q = tgeom.to_mvt_coords(s, matrix, z, x, y)
                n += 0 if q.is_empty else 1
        dt = (time.perf_counter() - t0) * 1000
        print(f"  z{z}: {len(sample)} feats clip+simp+quant -> {n} tile-geoms"
              f" in {dt:.0f} ms")
    print(f"  prepare_feature: {len(feats)} feats -> {len(prepared)} "
          f"usable in {prep_ms:.0f} ms "
          f"({prep_ms / max(len(feats), 1):.2f} ms/feat)")
    return {"features": len(feats), "prepared": len(prepared),
            "prepare_ms": prep_ms}


def bench_serving():
    try:
        tiles = json.loads(_http(f"{API}/tiles")[2])["tilesets"]
    except Exception as exc:
        print(f"bench_serving: server unreachable ({exc}) — skipped")
        return None
    active = next((t for t in tiles if t["status"] == "active"), None)
    if not active:
        print("bench_serving: no active tileset — skipped")
        return None
    key = active["tileset_key"]
    base = f"{API}/tiles/{key}/archive.pmtiles"

    def pct(vals, q):
        return round(statistics.quantiles(vals, n=100)[q - 1], 1) \
            if len(vals) > 1 else round(vals[0], 1)

    out = {}
    # header range read (what PMTilesReader.open does)
    vals = [_http(base, {"Range": "bytes=0-126"})[0] for _ in range(20)]
    out["header_range_ms"] = {"p50": pct(vals, 50), "p95": pct(vals, 95)}
    # directory-ish mid-archive range
    vals = [_http(base, {"Range": "bytes=1000-50000"})[0] for _ in range(20)]
    out["mid_range_ms"] = {"p50": pct(vals, 50), "p95": pct(vals, 95)}
    # tail range
    size = int(_opener.open(urllib.request.Request(  # noqa: S310 — localhost benchmark URL
        base, method="HEAD")).headers["Content-Length"])
    vals = [_http(base, {"Range": f"bytes={size - 50000}-{size - 1}"})[0]
            for _ in range(20)]
    out["tail_range_ms"] = {"p50": pct(vals, 50), "p95": pct(vals, 95)}
    # conditional GET
    _http(base, {"Range": "bytes=0-0"})[1]
    vals = [_http(base, {"If-None-Match": '"' + active["sha256"][:16] + '"'})
            [0] for _ in range(10)]
    out["conditional_get_ms"] = {"p50": pct(vals, 50)}
    # dynamic endpoint (release-pinned ST_AsMVT) — route takes release_key
    rkey = key.rsplit("-", 1)[0] if key.endswith("-webmerc") else key
    dyn = f"{API}/dynamic/{rkey}/country/3/3/3.mvt"
    try:
        vals = [_http(dyn)[0] for _ in range(10)]
        out["dynamic_mvt_ms"] = {"p50": pct(vals, 50),
                                 "p95": pct(vals, 95)}
    except Exception as exc:
        out["dynamic_mvt_ms"] = {"error": str(exc)}
    print("  serving:", json.dumps(out))
    return out


def main():
    proj = bench_projection_vectorised()
    try:
        from meridian.db import connect
        conn = connect()
    except Exception as exc:
        print(f"bench_geometry: DB unreachable ({exc}) — skipped")
        geo = None
        conn = None
    else:
        try:
            geo = bench_geometry(conn)
        finally:
            conn.close()
    srv = bench_serving()
    result = {"projection": proj, "geometry": geo, "serving": srv,
              "note": "single workstation; not planet-scale"}
    print(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    main()
