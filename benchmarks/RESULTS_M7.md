# RESULTS_M7 — Visual Geographic Engine, Raster Infrastructure, Terrain, Interactive Map

GEO-0009 milestone workstreams E–M (partial; O/P pending at time of
writing). Dev-grade, consistent with prior milestones.

## What was built

### Raster data model + COG pipeline (H)
- `db/migrations/0012_raster.sql` — `raster_assets` (immutable,
  versioned, sha256-pinned, licence_domains, STAC-shaped metadata) and
  `raster_tilesets` (built→active→retired serving configs).
- `meridian/raster/` — model (JSON-Schema metadata validation),
  cog (inspect / validate_cog / convert_to_cog / window_for_bounds via
  rasterio 1.5.2 + GDAL 3.12.2 wheels), stac (Item/Collection
  projection), service (ingest/register_tileset/activate/publish),
  jobs (`raster_ingest` durable workflow registered in
  `pipeline.build_engine`), server (FastAPI :8792).

### Raster tile serving API (I)
`GET /v1/raster/assets[/{id}]`, `/v1/raster/collections[/{id}/items]`
(STAC), `/v1/raster/tilesets[/{key}[?generation=]]`,
`GET /v1/raster/tilesets/{key}/{z}/{x}/{y}.{png|webp|terrarium}`.
On-demand windowed COG reads; ETag + If-None-Match 304;
Cache-Control public max-age=300; attribution + asset headers.
Bounds/zoom/coord guards; SSRF boundary = registered locators only.

### Pilots (J/K) — real data, `benchmarks/pilot_raster.py` (66 s)
| Workstream | Dataset | Item | Result |
|---|---|---|---|
| J terrain | cop-dem-glo-30 (new manifest, licence verified, AWS Open Data) | Copernicus_DSM_COG_10_N46_00_E008_00_DEM | terrarium tileset active; rendered z12 tile decodes to **1951.6 m** elevation (Bernese Alps AOI 8.05–8.55°E, 46.35–46.75°N) |
| K imagery | sentinel-2-cogs (manifest verified/open) | S2A_32TMS_20261201_2_L2A, 0.12% cloud | TCI JP2 window → RGB uint8 COG → png tileset active; tile renders 200 |

Both ingested through `RasterService` into the content-addressed
store with licence_domains=["open"] and attribution preserved.
Result JSON: `benchmarks/pilot_raster_result.json`.

### Integrated app (M, partial)
`renderer/src/main.js` fetches active raster tilesets from :8792 and
injects `raster`/`dem` sources + `raster`/`hillshade` layers beneath
vector layers; `?raster=<keys|all>` selector; degrades gracefully
when raster API is down. Search + routing + inspect already wired
(GEO-0007/0008).

## Verification actually run
- `pytest tests/test_raster.py` — **15 passed** on scratch
  `meridian_test` @ PostGIS 127.0.0.1:55432 (incl. HTTP route tests,
  render PNG, 304, 404 guards, generation lifecycle).
- `renderer npm test` — **42/42 pass** (incl. text.js typography).
- `python benchmarks/pilot_raster.py` — exit 0, both tilesets active,
  tile render verified (PNG magic + decoded elevation).
- `uvicorn meridian.raster.server:app` — boots clean.
- UPDATED 2026-12-04: bounded raster tile cache implemented and
  verified (`meridian/raster/cache.py`, 9/9 cache tests); browser E2E
  executed — `e2e/run.mjs` 17/17 incl. raster PNG + Terrarium DEM
  decode and hillshade elevation (GEO-0010 closeout).
- NOT RUN: full repo suite this session; load/benchmark of raster
  serving; hardware-GPU render timings (E2E used software WebGL).

## Known limitations (honest)
- ~~Raster tiles are computed per request; no tile cache~~ RESOLVED
  2026-12-04: bounded content-addressed LRU cache in
  `meridian/raster/cache.py` (per-process dirs, atomic writes,
  admin-gated stats). Multi-worker deployments get per-process caches;
  a shared cache/CDN remains future work (R1-3 partially addressed).
- Hillshade is client-side from terrarium DEM; no server-side
  shaded-relief or multi-band compositing yet.
- Sentinel-2 pilot used TCI true-colour JP2 (single asset) rather
  than per-band COG compositing; band math (NDVI etc.) not exposed.
- `nasadem`, `gebco-2026-grid`, `gsi-japan-demtile` remain
  `accepted_with_restrictions` — not used for publishing.
- Reviews R2/R3 pending; workstreams L polish and final O/P pending.
