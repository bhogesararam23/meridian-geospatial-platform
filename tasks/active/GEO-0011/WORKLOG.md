# GEO-0011 — Worklog

Ledger of commits and verification evidence. Format: SHA — scope —
validation — push status.

## 2025-12-04 (continued thread)

- `9cac36d` fix(GEO-0011): merge all zoom partitions in PMTiles assembly
  — `tile_assemble` overwrote `tiles` per partition so only the last
  zoom survived. Streaming k-way merge + dup/conflict detection +
  actual-zoom metadata. Validated: `tests/test_tile_assemble.py` 7/7.
- `bf73465` feat(GEO-0011): optional `tileset_key` base override for
  rebuilds — needed because single-matrix `register_tileset` doesn't
  return keys; deterministic `{release_key}-{matrix}` fallback added
  to `tile_activate`. Validated: `test_tile_jobs_db.py` additions.
- `198d4b2` feat(GEO-0011): pilot archive rebuilt multi-zoom; deploy DB
  port + E2E — `tile_build` workflow produced
  `rel-m5-pilot-01-v2-webmerc` (1235 tiles z0–8, sha 74bdbc1a…;
  previous active had 776 tiles z0–3 sparse). Old row retired.
  Verified: PMTiles reader zoom histogram, tile server 200s,
  gateway `/v1/tiles/.../tilejson` + tile fetch, Playwright world-view
  render, `node e2e/run.mjs` world-zoom vector assertion.
  compose: postgis → `127.0.0.1:55432` for operator CLI.
- `57d8ef4` fix(GEO-0011): isolate deploy compose project; Postgres
  port 55433 — `name: meridian-deploy` prevents container/network/
  volume collision with dev project (previously deploy `up` replaced
  dev postgis and shared `pgdata`). Verified clean install on fresh
  volumes: migrate exit 0, all services healthy, `apikey create`,
  `/v1/system/capabilities` + `/v1/data/datasets` 200 via :8080.
  NOTE: first `up` had migrate race postgis init (exit 1, connection
  refused); second `up` succeeded — depends_on already
  `service_healthy`; likely postgis healthcheck passed during initdb.
  Watch item: may need migrate retry or postgis init completeness.

## Verification commands (actual)

- `python -m pytest tests/test_tile_assemble.py` — 7 passed
- `python -m pytest tests/test_tile_jobs_db.py` — 10 passed (container,
  `meridian_test` DB)
- PMTiles zoom histogram of `rel-m5-pilot-01-v2-webmerc` — entries at
  z0–z8 (1235 tiles)
- `node e2e/run.mjs` against local stack — 17/17 incl. world-zoom
- `docker compose -f docker-compose.deploy.yml --env-file .env.deploy
  up -d` — all healthy; gateway 401 without key; 200 with key

## 2025-12-04 (cont.)

- `45c4ce6` docs(GEO-0011): task packet + worklog — reconstructed M9
  scope (no milestone brief in-repo; workstreams self-derived).
- `ac69686` fix(GEO-0011): bound raster renders; 120s gateway timeout
  for tiles — root cause of deploy-stack raster 503s: unbounded
  CPU-heavy COG renders in FastAPI threadpool blew the 30s proxy read
  timeout under cold-cache bursts. `MERIDIAN_RASTER_MAX_RENDERS`
  semaphore (default 4) + raster tile paths now use BIG_READ.
  Tests: 36/36 on meridian_test.
- `56b5f40` test(GEO-0011): waitDecodeIdle before search UI checks —
  SwiftShader decode of z0-8 archive starved DOM updates; E2E 18/18.
- `3414cb9` feat(GEO-0011): /v1/data/coverage + tile-build bounds —
  tile-build bounds — catalogue.coverage() per-family summary;
  tile_assemble accumulates per-zoom tile-footprint unions and
  register_tileset persists manifest.bounds (finest-zoom union);
  pilot archive backfilled (z8 union: W-81.56 S5.62 E140.63 N54.98).
  Live-verified via gateway with data:read key; scope denial verified
  with map-only key (403). 27 tests pass.

## Known issues

- Deploy-stack E2E (E2E_APP/E2E_API pointed at :8080/:8080) showed
  raster tile 503s/timeouts and DEM decode=0 during burst; a manual
  30-concurrent curl showed 4×200/26×404 (edge tiles legitimately
  404), no 503 — suggests cold-cache stampede or transient CPU
  contention, NOT yet root-caused. Workstream F.
- `docker-compose.deploy.yml` migrate raced postgis on first boot of
  a fresh volume (see above).
- e2e/artifacts*.png show local modifications (screenshots) — not
  committed.

## 2025-12-04 (mandate received)

- `c272fdd` docs: BASELINE_AUDIT.md + TASK.md rewritten for full M9
  mandate (packages M9-A..O; all inherited items classified).
- `3a2e1ae` fix: migrate connect-retry (MERIDIAN_MIGRATE_WAIT_S=60s)
  + pg_advisory_lock — closes §5.2 fresh-volume race.
- `4f6a47b` test: PMTiles edge cases — bad version, short header,
  entry overrun, checksum mismatch, z0+z5+z12 merge, z/x/y readback.
  12/12 pass.
- `1dcd128` docs: DECISIONS.md (D1–D5) + BLOCKERS.md gap register.

### Verification this session
- pytest test_tile_assemble.py: 12/12
- pytest test_e2e_db.py -k migrat: 1/1; `db migrate` idempotent
- Prior: 36/36 gateway+raster, E2E 18/18, deploy clean-install

## 2025-12-04 (session 2)

- `fbe022e` feat: raster_terrain pipeline — hillshade/slope/aspect
  derivatives from DEM COG (Chebyshev-1 nodata dilation fix);
  verified live end-to-end (slope tileset z8-14, tiles render 200).
- `2278677` feat: source freshness (M9-J core) — migration 0014
  `source_checks`, `meridian/freshness.py` (HEAD/GET-range probes via
  pick_download_url; current/changed/unavailable/not_monitorable;
  report adds stale-vs-cadence + unknown), CLI
  `freshness check|report`, `GET /v1/data/freshness`.
  8/8 DB tests pass; live check vs download.geonames.org = 200.

### Verification this session
- pytest tests/test_freshness.py: 8/8 (meridian_test)
- Migration 0014 applied to dev `meridian` + `meridian_test`
  (last_modified stored as text — HTTP-date is opaque); both DBs
  carry final-file checksum d30ceb58
- `freshness check --dataset geonames` live: status=current,
  http_status=200
- `freshness report` live: 1 current / 2 unknown

### Known limitation (freshness)
- GeoNames/GNIS records point at directory/API landing URLs, not
  versioned files → fingerprint headers all null → can only report
  current/unavailable, never changed. Real change detection needs
  per-file download_urls (e.g. geonames allCountries.zip) — registry
  data fix, not code. M9-J remaining: scheduled runs, change→
  re-ingest trigger, per-dataset file URLs.
- `946d56a` feat: `.mrregion` packages (M9-K) — meridian/region/
  package.py + CLI `region build|verify`; ZIP w/ manifest.json
  (schema 1.0) + vector PMTiles + raster source COGs, bounds
  intersection filter, sha256 self-check. Live-built
  data/artifacts/ch-pilot-v1.mrregion (vector z0-8 + DEM/S2/slope
  COGs), verify ok. 5/5 DB tests.

### Verification this session (cont.)
- pytest tests/test_region_pkg.py: 5/5 (meridian_test)
- `region build` + `region verify` on dev DB: ok=true, 4 entries

### Known limitation (.mrregion)
- Ships whole active artifacts intersecting bounds — no tile/COG
  subsetting; remote (s3://) locators read fully into memory (§8.4
  caveat). Region registry/release-of-regions not modeled.
- `872e7a2` feat: coverage grid + gaps (M9-D) — catalogue.
  coverage_grid/coverage_gaps (slippy-tile cell math, per-family
  bounds union, cap 500k cells/zoom≤10) + GET /v1/data/coverage/
  grid|gaps. Live: vector 33 cells, raster 1, routing 1 @z4.
  7/7 DB tests.

### Verification this session (cont.)
- pytest tests/test_coverage_grid.py: 7/7 (meridian_test)
- live coverage_grid z4 + gaps query on dev DB: sane output

### Known limitation (coverage)
- Grid computed per-request from bounds (not a persisted cell
  index); cell = intersects-bounds (conservative). Explorer UI and
  per-dataset gap attribution still open (M9-D remainder).
- `232d408` feat: curated OpenAPI (M9-L) — per-method proxy routes
  (unique operationIds, warnings gone), scripts/export_openapi.py →
  docs/api/openapi.json snapshot, drift test, docs/api/OPENAPI.md.
  openapi 4/4 + gateway 20/20 pass.

### Verification this session (cont.)
- pytest tests/test_openapi.py: 4/4; tests/test_gateway.py: 20/20
- app.openapi(): 25 paths, 29 ops, all operationIds unique
