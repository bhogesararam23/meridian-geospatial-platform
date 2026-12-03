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
