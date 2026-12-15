# GEO-0009 — M7 Visual Geographic Engine, Raster Infrastructure, Terrain, Interactive Map

**Status:** implemented

Two connected objectives per owner directive (2026-12-03):

1. **Close GEO-0008 (M6) commitments** — routing correctness gaps
   (direction honesty, matrix snap accuracy, map-match, alternatives
   disclosure), renderer route integration, regional offline graph
   package, formal handoff/reviews/benchmarks.
2. **Build M7** — evolve the original TypeScript/WebGL2 renderer into
   Meridian's visual geographic engine: vector + raster + terrain +
   imagery + multilingual labels + routing overlays + interactive app.
   Plus Meridian-owned raster/COG pipeline, DEM/hillshade pilot,
   Sentinel-2 imagery pilot, Style Spec extension, M4 defect closure.

## Hard constraints
- No MapLibre/hosted map services/hosted glyph APIs.
- Real data only; honest uncertainty; licence domains preserved.
- DB tests ONLY against scratch databases (meridian_test or
  disposable); regression guard added after GEO-0008 incident.
- Next migration number: check db/migrations (0010 exists -> 0011).
- Commit logically; push after coherent changes; verify remote SHA.

## Workstream order
A M6 audit+correctness · B route overlay in renderer · C offline
package · D M6 reviews/docs/handoff · E renderer architecture ·
F M4 tile defects · G typography/labels · H raster data model+COG
workflow · I raster tile API · J DEM/terrain/hillshade · K imagery
pilot · L style spec + basemap · M browser app · N geo/security/
perf tests · O 3 adversarial reviews · P benchmarks+docs+handoff.
