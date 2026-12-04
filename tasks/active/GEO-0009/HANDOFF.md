# GEO-0009 — Handoff (M7 Visual Geographic Engine)

Date: 2026-12-03. Branch: `main`. HEAD at handoff: see `git log`
(latest M7 commit `9f84c5e`; gateway work continues under GEO-0010).

## State
- Workstreams A–M substantially complete and committed; reviews R1–R3
  dispositioned in `REVIEWS.md`; evidence in `benchmarks/RESULTS_M7.md`;
  ledger in `WORKLOG.md`.
- Raster subsystem live on :8792 (pilot DB `meridian`): assets
  `cop-dem-glo-30/S2...` published; tilesets `cop-dem-glo-30-pilot`
  (terrarium) + `sentinel-2-pilot` (png) active.
- Vector tileset `rel-m5-pilot-01-webmerc` active (z0–8); search,
  routing, raster services verified; gateway :8800 fronts all (GEO-0010).

## Verified
- tests/test_raster.py 16/16, test_gateway.py 7/7 (meridian_test).
- renderer npm test 42/42.
- pilot_raster.py real STAC→COG ingest 66 s; terrarium elev 1951.6 m.
- Gateway live smoke all families 200 + auth paths.

## Verified (updated 2026-12-04, GEO-0010 closeout)
- tests/test_raster.py green on meridian_test; renderer npm test 46/46.
- Raster tile cache implemented (`meridian/raster/cache.py`, commit
  `8b3488f`+): bounded LRU, content-addressed keys incl. asset sha +
  generation, atomic writes, per-process dir isolation, `/v1/raster/
  cache` stats admin-gated (path leak removed).
- Hillshade correctness fixes landed (`accf8c4` latitude-aware,
  nodata); raster band/colormap validation (`ce55f4f`); attribution
  exposed on tileset listings (`9f84c5e`).
- Browser E2E executed via `e2e/run.mjs` (Playwright, software WebGL):
  17/17 — vector tiles, raster PNG + DEM Terrarium decode, hillshade
  elevation, search→camera, routing, resize, mobile, raster-outage
  resilience, no third-party requests.
- Engine fix: out-of-minzoom sources no longer request thousands of
  clamped parent tiles (`016a72e`).

## Not done / risks
- No server-side hillshade/compositing; client-side only.
- Line-label placement along line geometries not implemented
  (point labels + script profiling are; font fallback is
  platform-dependent — disclosed in renderer/src/text.js).
- Pilot PMTiles archive physically contains z8 tiles only (G2-5) —
  lower-zoom overview tiles were never written; vector detail needs
  z≥8 over pilot AOIs.
- meridian_test scratch DB was truncated during test runs (by design);
  rebuild tile/search/routing generations there if needed.

## Next actions
1. M9: fix tile-build zoom coverage (write z0–7 overview tiles),
   per-family rate budgets, real multi-worker load benchmark.
2. If M7 resumes: line labels along geometries, server-side
   compositing/hillshade.
