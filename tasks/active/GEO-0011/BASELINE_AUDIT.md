# GEO-0011 — Baseline Audit (Part I §1)

**Date:** 2025-12-04 · **Auditor:** Devin (SWE-2) · **Branch:**
`task/GEO-0011-global-expansion`

## Git state

- `main` HEAD: `539518b` (matches mandate base SHA).
- Branch HEAD at audit start: `f291abb` — 9 commits ahead of `main`,
  merge-base `539518b141d0e4aeb8c93ef91b45218263497455`.
- All 9 commits inspected: PMTiles multi-zoom merge fix + tests,
  tileset_key override, pilot archive rebuild (z0–8 verified),
  deploy compose isolation (`meridian-deploy`, PG 55433), raster
  render semaphore + 120s gateway timeout, coverage endpoint +
  tile-build bounds, E2E decode-idle fix, task packet/worklog.

## Verification actually performed this milestone

- `pytest tests/test_tile_assemble.py` — 7/7 (host).
- `pytest tests/test_tile_jobs_db.py` — 10/10 (in deploy container,
  `meridian_test`).
- `pytest tests/test_gateway.py tests/test_raster.py` — 36/36 on
  `meridian_test` after PG env fix.
- PMTiles reader zoom histogram of `rel-m5-pilot-01-v2-webmerc` —
  1235 tiles, entries at z0–z8.
- `node e2e/run.mjs` — **18/18** on local stack (world-zoom vector
  render, raster tiles, DEM/hillshade, routing, layers, mobile,
  raster-outage resilience, no third-party hosts).
- Deploy clean install: fresh `meridian-deploy` volumes → migrate →
  all healthy → apikey → `/v1/system/capabilities` +
  `/v1/data/datasets` 200 via :8080. `/v1/data/coverage` live-verified
  with real bounds; scope denial (403) verified.

## Classification of inherited M9 items

| Item | Status | Evidence |
|---|---|---|
| PMTiles multi-zoom assembly (A) | Implemented + verified | merge fix, 7 tests, rebuilt archive read back via pmtiles.Reader |
| Pilot archive rebuild | Implemented + verified | 1235 tiles z0–8; old retired; E2E world render |
| Deploy isolation (P) | Implemented + verified | clean-install run; volumes/networks/ports separated |
| Deploy migrate race (§5.2) | **Partially implemented — OPEN** | migrate exited 1 once on fresh volume (conn refused during initdb); second `up` succeeded; no retry logic yet |
| Coverage endpoint (§5.3/§6.3) | Partially implemented | `/v1/data/coverage` family-level only; no spatial cell index, no gaps, no per-region detail |
| Raster concurrency (§5.4) | Partially implemented | semaphore + timeout verified by unit test + E2E; no dedicated cold/warm/same-tile stress suite yet |
| PMTiles edge-case tests (§5.1) | Partially implemented | happy-path multi-zoom only; no dup/conflict/corrupt/truncated/ordering tests yet |
| Global source programme (§6) | Not implemented | registry = 22 providers/23 datasets (catalogue, not coverage); no new admissions this milestone |
| Multi-region pilots (§6.2) | Not implemented | pilots remain: Delaware routing, Swiss/AOI raster+vector, GeoNames sample |
| Streaming extraction (§7.1) | Partially implemented (pre-existing) | pipeline has staged artifacts; per-format streaming audit not done |
| Global GeoNames (§7.2) | Partially implemented | bounded sample only; no full alternate-names ingestion |
| Canonical quality (§7.3–7.4) | Partially implemented | proposal/acceptance pipeline exists; quality reports not wired to gates |
| Centroid fallback (§8.1) | **Not fixed — OPEN** | `_degraded_point_entry` still converts oversized polygons/lines to centroid points |
| Spatial tile partitioning (§8.3) | Partially implemented | partitions are (matrix, zoom); no spatial subdivision within zoom |
| Bounded-memory assembly (§8.4) | Partially implemented | Writer spools to BytesIO then `buf.getvalue()` materialises full archive — NOT bounded for large archives |
| Renderer labels (§8.7) | Partially implemented | line-label placement gap known from M7 |
| Visual regression (§8.8) | Partially implemented | E2E screenshots exist; no deterministic fixture suite |
| Search quality/eval (§9) | Partially implemented | Postgres-native engine works; no 300-query golden set |
| Routing regions/adapters (§10) | Partially implemented | single Delaware TIGER pilot; TIGER-only adapter; alternatives stub |
| Raster scale/terrain (§11) | Partially implemented | COG ingest + tiles + DEM tileset live; no hillshade/slope/NDVI derivative workflows; ingest reads whole file |
| Freshness system (§12) | Not implemented | no source monitors, change detection, or freshness API |
| Regional releases/.mrregion (§13) | Not implemented | subsystems versioned independently; no region product manifest or offline package |
| DB/storage/worker scale (§14) | Not implemented | no partitioning review, no worker lease audit |
| OpenAPI/SDK/docs (§15) | Partially implemented | gateway + TS SDK + PUBLIC_API.md exist; no curated OpenAPI for proxied families; SDK lacks coverage/freshness/regions |
| Ops/security (§16) | Partially implemented | auth/scopes/RL/body limits done; no metrics endpoint, no backup/restore drill, no TLS profile |
| Benchmarks (§17) | Not implemented | `benchmarks/RESULTS_M8.md` says deferred; no M9 numbers |
| CI/reviews (§18–20) | Partially implemented | provider-quality workflow exists; no M9 reviews yet |

## Data state (dev DB `meridian`, host PG :55432)

- `tile_tilesets`: 2 rows — `rel-m5-pilot-01-v2-webmerc` active
  (1235 tiles z0–8, manifest.bounds backfilled), old retired.
- `raster_tilesets`: `cop-dem-glo-30-pilot` + `sentinel-2-pilot`
  active (z8–14, Swiss AOI ~8.05–8.55E 46.35–46.75N).
- `routing_graph_generations`: 1 active (Delaware, 167,746 nodes /
  334,879 edges).
- `search_index_generations`: 1 active, 51,246 documents (GeoNames
  bounded sample).
- Deploy DB (`meridian-deploy`, PG :55433): intentionally empty
  post-clean-install; smoke key only.

## Blockers / dependencies

- Full GeoNames ingest: ~400MB dump download — feasible but heavy;
  schedule as dedicated work package.
- Source-rights research for new admissions requires web verification
  per dataset — time-boxed, evidence recorded in dataset cards.
- Hardware: software WebGL (SwiftShader) makes browser E2E slow
  (~15–45s decode); visual-regression suite must tolerate this.
