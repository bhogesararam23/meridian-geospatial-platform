# GEO-0009 Worklog

## 2026-12-03 — start
- Verified base: main @ 3a3f249 clean, pushed to origin.
- Read AGENTS.md, PROJECT_STATUS.md, ROADMAP.md, task packet.
- M6 state verified: routing engine/service/API live; Delaware TIGER
  graph active (167,746 nodes / 334,879 edges, 99.93% connected);
  route/matrix/isochrone/map-match verified on real data; 26 routing
  tests green on isolated meridian_test DB.
- GEO-0008 HANDOFF.md / REVIEWS.md / RESULTS_M6.md absent — to create.
- PROJECT_STATUS.md does not yet mention GEO-0008 — to update.
- DB safety: added meridian_test scratch DB; db_util warning added;
  formal refuse-non-scratch guard is workstream A.

## 2026-12-03 — workstreams A–D complete (M6 closeout)

- A: oneway 'unknown' honesty (migration 0011, TIGER, engine,
  direction-unknown warning, graph rebuilt 8bfb4d19); matrix virtual
  snap positions; isochrone seeded-origin + network_reachability
  disclosure; map-match Viterbi/HMM; tests/db_util scratch-DB guard +
  test_db_guard.py. Commit 454ef1c.
- B: renderer overlay contract (addOverlay/fitBounds) + Route panel
  (O/D from search, profile/objective, route line + A/B markers,
  maneuvers, warnings). Verified vs live API. Commit e67751d.
- C: offline packages — package.py export/verify/load (.mrgpkg.json.gz,
  sha256) + offline.py DB-free route/matrix/nearest/isochrone/
  map-match; real Delaware export 15.5 MB, route parity 13 m/84 km.
  Commit fd7079e.
- D: 3 adversarial review passes -> tasks/active/GEO-0008/REVIEWS.md
  (1.1 same-edge-oneway fixed b03747b, 3.1 deterministic export fixed,
  9 accepted+disclosed, 1 open-minor); HANDOFF.md; RESULTS_M6.md;
  PROJECT_STATUS.md updated. ADR-0013 already covers engine decision —
  no new ADR needed.
- Benchmarks (RESULTS_M6): route 45km 1.43s warm; matrix 5x5 7.9s;
  isochrone 15min 0.64s; map-match 20pt 8.0s; offline load 8.1s.

## 2026-12-03 — workstreams E + F (M7 renderer spec v2; M4 tile defects)

- E (partial): Style Spec v2 — raster/dem source types, raster/hillshade
  layer types, v1 still accepted; pure hillshade.js module; engine.js
  textured-tile shader/VAO + raster/dem tile pipeline + ordered imagery
  pass; main.js v2 style; 36 renderer tests green. Commit a7f17ed.
- F: all four M4 defects remediated —
  * capped large features emit marked centroid-point fallback
    (_degraded) instead of vanishing (engine.build_tileset +
    jobs.tile_partition_encode; degraded_features stat);
  * dynamic /dynamic endpoint now mirrors static tileset: layer per
    sanitized entity_class, public_id+name allowlist, stable feature
    ids, mvt.encode — entity_id no longer leaks;
  * polar matrices apply input-space antimeridian split (polar stereo
    is continuous across ±180); GEOM_PREP_VERSION 1.1;
  * PMTiles s3 full-GET re-verifies sha256; range requests rely on
    activation checksum + TLS (documented in code).
  Tests: 20 geom + 11 server (incl. new parity test) + 3 jobs DB green
  on meridian_test. Commit 4c5b1f6, pushed.

## 2026-12-03 — workstream G (multilingual typography, first increment)

- renderer/src/text.js: grapheme segmentation (Intl.Segmenter), script
  classification (latin/greek/cyrillic/cjk/arabic/hebrew/indic/thai/...,
  combining-mark inheritance), needsShaping/isRTL flags, textProfile().
- engine.js: label path rewritten — per-label Canvas2D rasterization
  into cached GL textures (bounded 256-entry cache); platform text
  engine supplies grapheme clusters, bidi, ligatures, complex-script
  shaping. Collision uses real measureText advances. ASCII bitmap
  atlas retired (glyphs.js kept for reference). renderer.textCoverage()
  exposes observed scripts.
- 6 new node tests; 42/42 renderer tests pass. Commit 3df3106, pushed.
- NOT DONE in G: line-label placement along geometries, label
  flipping/rotation, priority classes beyond layer order, glyph
  fallback disclosure UI. Canvas path is dev-grade: one texture per
  unique label string (cache-bounded); very label-dense styles may
  churn the cache.

## 2026-12-03 — workstreams H–M (raster subsystem + pilots + app wiring)

- migration 0012: raster_assets + raster_tilesets (built->active->
  retired, immutable versioned assets, sha256 pins, licence_domains).
- meridian/raster/: model.py (jsonschema-validated STAC-shaped
  metadata), cog.py (inspect/validate_cog/convert_to_cog/window reads),
  stac.py (Item/Collection), service.py (ingest/register/activate/
  publish; /vsicurl range reads; SSRF boundary = registered locators
  only), jobs.py (raster_ingest workflow), server.py (FastAPI :8792 —
  assets/collections/STAC/tilesets + on-demand PNG/WebP/Terrarium
  tiles, ETag/304, bounds+zoom guards).
- pipeline: raster_ingest registered in build_engine.
- Tests: tests/test_raster.py 15 tests green on meridian_test
  (cog/metadata/stac/paths/DB lifecycle/render/HTTP routes).
- Commits: 95f0ade (subsystem), 57cba97 (route tests).
- Pilots (benchmarks/pilot_raster.py, 66 s):
  * J: Cop DEM GLO-30 (new manifest, licence verified) ->
    Copernicus_DSM_COG_10_N46_00_E008_00_DEM window -> terrarium
    tileset; rendered tile decodes to 1951.6 m (Bernese Alps).
  * K: Sentinel-2 L2A TCI (S2A_32TMS_20261201_2_L2A, 0.12% cloud) ->
    RGB png tileset; tile renders 200.
  * result: benchmarks/pilot_raster_result.json. Commit 537118f.
- App: main.js fetches active raster tilesets (:8792) and injects
  raster/hillshade sources beneath vector layers; ?raster=<keys|all>.
  Commit 2cc8149. Renderer 42/42 tests green.
- KNOWN LIMITS: tile render is uncached windowed read per request
  (fine at pilot scale; needs tile cache/CDN before production);
  hillshade computed client-side from terrarium DEM (renderer E);
  no raster overview pyramid serving yet (GDAL picks overviews);
  multi-band >3 visual composites not exposed; colormap ramps are a
  small built-in set.

## 2026-12-03 — session 2: audit fixes + closeout docs

- Raster tile cache spike: bounded LRU tile cache added to raster
  service (explicit max_bytes bug fixed — MiB multiplier removed).
- Hillshade/terrain audit (§7): three real defects fixed in
  `accf8c4` — latitude-blind cellDeg resolution (cos(lat) error ~31%
  at 46°N), nodata alpha poisoning (-32768 m fake cliffs), Web-Mercator
  pixel-size formula. Golden tests added; renderer 42/42 green.
- Raster audit (§8): explicit colormap contract + predictable band
  errors (`ce55f4f`).
- Typography G: 6/6 previously-failing tests now pass (`3df3106`);
  canvas-rasterized labels done; line labels/rotation remain optional.
- R2 review: raster tileset listing lacked attribution -> fixed
  (`9f84c5e`, join raster_assets.attribution; 16/16 raster tests).
- R3 integrated pass incl. GEO-0010 gateway: findings + dispositions
  recorded in REVIEWS.md (type-join bug, httpx timeout kwarg, scope
  gap on /v1/indexes, cache/retention/JS-SDK gaps honestly listed).
- RESULTS_M7.md updated with H–M evidence; remaining gaps: uncached
  raster tiles, no server-side hillshade, browser E2E pending.
- NOTE: meridian_test tile_build workflow state was wiped by
  truncate_canonical during gateway test runs (scratch DB by design);
  pilot DB (meridian) unaffected — 51,246 entities, rel-m5-pilot-01
  active, both raster tilesets active.
