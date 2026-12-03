# GEO-0006 Handoff — M4 Tile Infrastructure, Distribution & Original Renderer

**Status:** COMPLETE — all workstreams A–N executed; three adversarial
review passes dispositioned; end-to-end browser rendering verified
against a real Natural Earth PMTiles archive.
**Branch:** `main` (direct-to-main policy, consistent with GEO-0001–0005)
**Commits:** `b8de844` storage+tile engine+server · `b9f8d37` decomposed
tile-build workflows · `160aa80` renderer + metadata fixes (pushed) ·
final commit (this handoff + review remediation + benchmarks + CI)
follows immediately.
**Working tree:** clean at handoff write time.

## What was built

- **Storage** (`meridian/storage/`): content-addressed ObjectStore
  protocol; LocalStore (atomic publish, Windows-safe); S3Store (boto3,
  MinIO-tested, idempotent put); `file://`/`s3://`/legacy-path locators.
  Release artifacts rewired onto it — no absolute paths.
- **Tile matrices** (`meridian/tile/matrix.py`): webmerc EPSG:3857 +
  custom arctic EPSG:3413 / antarctic EPSG:3031 polar-stereographic XYZ;
  latitude routing, never clamps.
- **Geometry prep** (`meridian/tile/geom.py`): antimeridian split →
  pyproj → per-tile clip → zoom simplification → MVT quantization;
  GEOM_PREP_VERSION recorded.
- **Tile engine** (`meridian/tile/engine.py`): release geojson → MVT
  (layer per entity_class, property allowlist, stable ids) → PMTiles
  (gzip, mtime=0 deterministic) → store → tile_tilesets registry
  (migration 0008); licence-domain gate refuses 'unclassified'.
- **Workflows** (`meridian/tile/jobs.py`): `tile_build` parent
  (plan→assemble→activate) + `tile_partition` children with
  deterministic idempotency keys; content-addressed MERPT1 part files;
  checksum-verified assembly; bounded child polling → RetryableError.
- **Serving** (`meridian/tile/server.py`): /tiles, TileJSON (real
  vector_layers), archive.pmtiles with Range/206/ETag-304/immutable,
  /dynamic/{release}/{layer}/{z}/{x}/{y}.mvt via PostGIS ST_AsMVT over
  manifest-pinned geometry versions (covering-today rule), polar-safe
  clipping, feature limit param.
- **Renderer** (`renderer/`): independent ESM + WebGL2 prototype —
  custom MVT/PMTiles decoders, style spec v1 with expressions,
  earcut triangulation (vendored ISC), hand-authored glyph font,
  tile manager, demo app. ADR-0011 records the independent-renderer
  decision (no MapLibre dependency in the render path).
- **Ops**: `meridian/ops.py summarize` tilesets section;
  `benchmarks/bench_m4.py` + `renderer/benchmarks/decode_bench.mjs`.
- **CI**: `.github/workflows/renderer-quality.yml` (node --test).

## Evidence

- Real pilot: Natural Earth `ne_10m_admin_0_countries` → release
  `rel-m4-ne-admin0-0001` (257 entities) → webmerc PMTiles **988 tiles
  z0–5**, rebuilt and activated 2026-12-03 after test-suite truncation.
- Browser verification: canvas render confirmed via readPixels —
  fill `#3d5a80` @0.55 over `#101828` → (41,60,88); 270k land pixels.
- Tests: Python `test_tile_geom` 18 + `test_tile_server` +
  `test_tile_jobs_db` + `test_storage` = 42 passed, 5 skipped
  (MinIO-gated) on real PostGIS; renderer `node --test` 27/27.
- Benchmarks (`benchmarks/RESULTS_M4.md`): geometry prep ~10.9 ms/feat;
  archive range p50 ~25–54 ms; conditional GET p50 ~29 ms; dynamic MVT
  p50 ~2.0 s; JS decode ~0.40 ms/tile @13.8 MB/s.
- Reviews: `tasks/active/GEO-0006/REVIEWS.md` — 19 findings, all
  HIGH/MED fixed with regression tests; residuals listed honestly.

## Known limitations (carried forward)

- Capped features (>4096 bbox tiles at a zoom) are counted but not
  tiled — needs a spatial index/quadtree descent.
- Dynamic endpoint emits a single MVT layer per request and lacks the
  static path's property allowlist parity.
- `matrix_for_feature` assigns features wholly by latitude — seam
  features at ±85.05° are clipped, not duplicated into polar matrices.
- Renderer: z≤25 tile-id bound, no glyph atlas, immediate-mode quads.
- Coverage is admin-0 countries only (Workstream I satisfied at
  prototype scale; additional datasets deferred to M5+).
- Dev-grade infra unchanged: single-node PostGIS, local object store
  default, CORS `*` on the tile server.

## Next actions

- GEO-0007 scoping: raster terrain/imagery tiles, more entity classes,
  glyph atlas + symbol icons, vector tile compression (protobuf is
  already minimal; consider Brotli for archive transport), CDN-oriented
  cache headers per matrix, S3 production hardening (multipart ETag
  verification), polar-matrix end-to-end demo page.
