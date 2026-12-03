# GEO-0006 Worklog

## 2026-12-02 — Start

- Verified `main` = `origin/main` = `2f46edf`, clean tree.
- Env audit: no Rust/clang/emcc → renderer will be TypeScript+WebGL2
  (ADR to record; core kept portable). boto3 present → S3 backend via
  boto3; pmtiles + mapbox-vector-tile + protobuf installed for MVT/PMTiles.

## 2026-12-02 — Storage abstraction + tile engine + server (checkpoint)

Workstream B (storage):
- `meridian/storage/__init__.py`: ObjectStore protocol (put/get/
  get_range/exists/head/delete), LocalStore (atomic os.replace w/
  Windows retry), S3Store (boto3, content-addressed keys, idempotent
  re-put via head), `open_store`/`read_ref`/`open_store_from_locator`.
- `meridian/release/engine.py` rewired: artifacts published via store,
  locators are `file://`/`s3://` refs, never absolute paths.
- `tests/test_storage.py`: local backend suite + MinIO-gated S3 tests.

Workstreams D–G (tile infra):
- `meridian/tile/matrix.py`: webmerc (EPSG:3857, |lat|<=85.0511) +
  custom arctic/antarctic polar-stereographic XYZ matrices
  (EPSG:3413/3031, ±20.5e6 m bounds). Latitude routing, never clamps.
- `meridian/tile/geom.py`: prepare_feature (antimeridian split ->
  pyproj transform -> per-tile clip+buffer -> zoom simplification ->
  MVT extent quantization, y-up origin bottom-left matching
  mapbox_vector_tile default). GEOM_PREP_VERSION recorded.
- `meridian/tile/engine.py`: release geojson artifact -> per-matrix
  fan-out -> MVT encode (mapbox_vector_tile 2.2.0, layer per
  entity_class, property allowlist, stable feature ids) -> PMTiles
  (pmtiles 3.8.1, gzip tiles mtime=0 deterministic) -> object store ->
  tile_tilesets registry (migration 0008). Licence-domain gate:
  refuses 'unclassified'.
- `meridian/tile/server.py`: FastAPI — /tiles, TileJSON, archive.pmtiles
  with Range/206/ETag-304/immutable cache, /dynamic/{release}/{layer}/
  {z}/{x}/{y}.mvt via PostGIS ST_AsMVT over manifest-pinned gvids
  (one geometry per entity, covering-today rule mirroring release
  export). ST_Affine verified empirically (7-arg float8 overload).
- Bug found+fixed: PMTiles header declared GZIP but tiles stored raw —
  now gzipped; antimeridian splitter `_split_antimeridian` (canonical
  cut_antimeridian only handled unwrapped >180 coords; in-range ±179
  jumps now shift-clip-shift correctly, boundary x>=180 fix).

Tests: tests/test_tile_geom.py (12), tests/test_tile_server.py (10,
DB-gated), tests/test_storage.py. Full suite with PostGIS:
282 passed, 5 skipped (MinIO-gated).

Real pilot: Natural Earth release rel-m4-ne-admin0-0001 -> webmerc
PMTiles, 988 tiles z0-5, verified via pmtiles Reader.

Deps added to requirements.txt: pyproj, mapbox-vector-tile, pmtiles,
fastapi, uvicorn, httpx.

## 2026-12-02 — Tile-build workflows (Workstream C)

- `meridian/tile/jobs.py`: parent `tile_build` pipeline
  (tile_plan -> tile_assemble -> tile_activate) + child
  `tile_partition` single-stage workflows. Partitions = (release,
  matrix, zoom); children get deterministic idempotency keys
  `tilepart:{release}:{matrix}:{z}:{params_hash}` and are claimed by
  ANY worker via SKIP LOCKED. Partition artifacts are content-addressed
  part files (MERPT1 format) in the object store — crash-safe, dedup on
  retry, checksum-verified at assembly.
- `tile_assemble` polls children (45s in-stage wait -> RetryableError
  reschedule, max 60 attempts), decodes parts, writes one PMTiles per
  matrix, registers tile_tilesets rows.
- `register_tileset` now idempotent: deterministic key
  `{release_key}-{matrix}`, ON CONFLICT DO NOTHING + sha-mismatch guard
  (nondeterministic rebuilds fail loudly instead of overwriting).
- Determinism fix: removed build_workflow UUID from PMTiles metadata —
  archives must be byte-identical for identical inputs; lineage moved
  to tile_tilesets.manifest.build_meta.
- Worker fix: run_loop's next_attempt_at probe now commits — an
  idle-in-transaction connection held AccessShare locks that blocked
  TRUNCATE (found via hung test suite).
- `tests/test_tile_jobs_db.py`: end-to-end build with 2 concurrent
  worker engines (plan->3 partition children->assemble->activate),
  duplicate submission replay + conflicting-input rejection,
  rebuild-reuse producing identical archive sha256. 3 tests, ~15s.
- Full suite: 295 passed, 5 skipped (MinIO-gated).

## 2026-12-03 — Renderer, serving verification, benchmarks, reviews

Renderer (Workstreams H–L):
- `renderer/` — independent TypeScript/ESM + WebGL2 renderer (ADR-0011):
  custom MVT decoder (`pb.js` varint/protobuf, `mvt.js` packed geometry
  command stream), PMTiles v3 reader (`pmtiles.js`), Web-Mercator unit
  projection (`mercator.js`), Meridian Style Spec v1 (`style.js`:
  fill/line/circle/symbol layers, expression eval incl.
  interpolate/step/case/concat/format), earcut triangulation
  (`vendor/earcut.js` + ISC LICENSE), hand-authored public-domain 5x7
  glyph font (`glyphs.js`), tile manager + GL engine (`engine.js`),
  demo app (`main.js`, `public/`).
- `renderer/test/`: 27 node:test tests — mvt, pmtiles, mercator, style,
  geometry, golden software-rasterizer regression, real-archive decode.
  Fixtures `sample.mvt`/`sample.pmtiles` generated by the Python stack.
- Decoder bugs fixed during bring-up: MVT geometry is a packed
  length-delimited varint stream (not repeated fields); Value
  float/double are fixed32/fixed64 wire types; `readValue` must iterate
  submessage bytes; layer `name`=field 1 / `version`=field 15;
  encoder drops duplicate closing ring vertex.
- Engine bug fixed: tiles marked "waiting" before PMTilesReader.open
  resolved were never retried; `preserveDrawingBuffer` enabled for
  readPixels verification.
- End-to-end verified in browser: real NE PMTiles rendered, fill
  #3d5a80 @0.55 over #101828 background confirmed via readPixels
  (41,60,88).

Serving fixes:
- `activate_tileset` missing explicit commit (conn.transaction() is a
  savepoint under psycopg3) — added; audited release activate/rollback
  (already commit).
- PMTiles tile data now gzipped to match header Compression.GZIP.
- Antimeridian splitter handles in-range ±179 jumps (canonical
  cut_antimeridian only handled unwrapped >180 coords).
- TileJSON `vector_layers` now emits real MVT layer names recorded in
  tile_tilesets.manifest at build time.
- Dynamic `/dynamic/` endpoint: polar geometries clipped to the
  Mercator band in EPSG:4326 before ST_Transform (was HTTP 500);
  `limit` query param added (default 50k, max 200k).
- `_parse_range` rejects `bytes=-0` (was a bogus 206).

Benchmarks (`benchmarks/bench_m4.py`, `renderer/benchmarks/decode_bench.mjs`;
results in `benchmarks/RESULTS_M4.md`):
- geometry prep ~10.9 ms/feature; serving range p50 ~25-54 ms;
  conditional GET p50 ~29 ms; dynamic MVT p50 ~2.0 s;
  JS decode ~0.40 ms/tile, 13.8 MB/s.
- Fixed bench env issues: urllib system-proxy bypass, localhost ::1
  resolution (use 127.0.0.1).

Ops: `meridian/ops.py::summarize` gained a tilesets section.

Adversarial reviews: three structured passes dispositioned in
`tasks/active/GEO-0006/REVIEWS.md` — 19 findings, all HIGH/MED fixed
(part-file bounds checks, capped-feature stats, S3 error
classification, renderer geometry-type guards, tileid precision
bounds), residuals documented.

CI: `.github/workflows/renderer-quality.yml` added (setup-node, npm ci,
node --test). Python suites unchanged.

Tests: `tests/test_tile_geom.py` 18, `tests/test_tile_server.py` +
`tests/test_tile_jobs_db.py` + `tests/test_storage.py` — 42 passed,
5 skipped (MinIO-gated) on real PostGIS; renderer 27/27.
