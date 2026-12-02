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
