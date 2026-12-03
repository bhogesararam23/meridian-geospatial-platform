# M4 Benchmarks — Tile Pipeline, Serving, Renderer Decode

Date: 2026-12-02. Hardware: single Windows workstation, Docker Desktop
PostGIS 3.4 (127.0.0.1:55432), local NVMe. **These are prototype-scale
numbers, not planet-scale claims.**

Dataset: Natural Earth 10m admin-0 countries — 257 canonical entities,
release `rel-m4-ne-admin0-0001`, webmerc tileset z0–z5 = 988 tiles,
PMTiles archive ~1.61 MB (benchmarked build sha256 `ac341a2c…`;
rebuilt 2026-12-03 archive `effc7bf0…`, same tile content — archive
sha embeds the per-build release_id in metadata).

## Commands

```bash
# geometry prep + serving latency
MERIDIAN_PG_PASSWORD=dev-local-only MERIDIAN_PG_PORT=55432 \
    python benchmarks/bench_m4.py

# renderer decode throughput (Node, file source — network excluded)
cd renderer && node benchmarks/decode_bench.mjs

# full tileset build (release -> 988 tiles -> PMTiles -> store)
# measured during bring-up: 26 s warm / 176 s cold-ish run
```

## Results

### Geometry preparation (`bench_m4.py`)

| stage | measurement |
|---|---|
| `prepare_feature` (antimeridian split → pyproj → bbox) | 257 feats → 257 usable in **2,793 ms** (10.9 ms/feat) |
| clip+simplify+quantize, 60-feature sample | z0: 550 ms → 60 tile-geoms; z3: 780 ms → 107; z5: 1,334 ms → 372 |

Per-feature cost is dominated by pyproj transform + shapely ops;
acceptable for regional builds, would need partitioning/sharding for
planet scale (documented limitation, not claimed otherwise).

### Static serving latency (HTTP Range, localhost)

| request | p50 | p95 |
|---|---|---|
| header range `bytes=0-126` | 54 ms | 178 ms |
| mid-archive range 50 KB | 27 ms | 50 ms |
| tail range 50 KB | 25 ms | 42 ms |
| conditional GET (If-None-Match → 304) | 29 ms | — |

Includes a fresh Postgres connection per request (tileset row lookup)
— connection pooling is a documented M5+ item. Range reads never load
the archive; `_read_range` does seek+read on the local store.

### Dynamic MVT endpoint (`/dynamic/{release}/{layer}/z/x/y.mvt`)

p50 **2,037 ms**, p95 2,184 ms for z3/3/3 (33 KB MVT, 257 candidate
geometries). The endpoint gathers release-pinned geometry_version_ids,
clips to the tile+buffer, transforms and runs `ST_AsMVT` per request.
Correct but not fast — it is a correctness/reference path, not the
distribution path. Optimizations (materialized release geometry table,
prepared statements, connection reuse) are future work.

### Renderer decode (`decode_bench.mjs`, Node 24, file source)

| metric | value |
|---|---|
| tiles decoded | 168 (sampled grid z0–z5) |
| MVT bytes | 934,141 |
| features | 1,447 |
| decode time | 67.6 ms total → **0.40 ms/tile** |
| throughput | ~13.8 MB/s decoded |

Browser-side decode is the same code path; observed frame cost in the
demo ~6–19 ms at z4 with 7–8 resident tiles (includes emit+upload).
Decode is NOT the bottleneck at this scale; per-frame CPU emit of all
visible geometry is the scaling concern (documented).

## Full build timing

`TileBuildService.build_tileset` for the NE release, webmerc z0–z5:
**26 s** (warm) and **176 s** (second run, cold OS caches + concurrent
load) producing 988 tiles. Single-process, in-memory fan-out; the
`tile_build` workflow decomposes the same work into per-zoom partitions
claimable by independent workers (see `tests/test_tile_jobs_db.py`).

## Limitations

- No Planetiler comparison run: fair comparison needs an equivalent
  OSM-scale extract; NE admin-0 is too small to differentiate. The
  architecture (two-pass prepare → per-zoom partition → content-
  addressed parts → assemble) follows the Planetiler sort-and-stream
  pattern by design; measured numbers above are the honest baseline.
- Dynamic endpoint latency is unoptimized (see above).
- Renderer numbers exclude GPU rasterization (browser-dependent).
- `localhost` vs `127.0.0.1`: on Windows, `localhost` resolves ::1
  first and each Python request pays a ~2 s failed-connect timeout —
  benchmarks use 127.0.0.1. Documented so results aren't misread.
