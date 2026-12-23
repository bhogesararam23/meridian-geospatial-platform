# Renderer residency / memory — measured browser evidence (#131)

Date: 2026-12-23
Issue: [#131](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/131)
Harness: `e2e/measure_residency.mjs` + `e2e/residency_fixture.py`
Raw JSON: `benchmarks/results/residency_browser_2026-12-23T11-55-16-086Z.json` (200 feats/tile) and `benchmarks/results/residency_browser_2026-12-23T11-57-32-977Z.json` (400 feats/tile)

## What was measured

Real Chromium (Playwright 1.66.1, Chromium 161.0.8219.4) loading the
production-shaped `renderer/dist` build (`npm run build` output — the same
flattened layout `deploy/nginx.conf` serves) against a **mock gateway**
that serves one synthetic PMTiles archive. The page was driven through
`window.__meridian.renderer.setCenter/setZoom` across 8–13 region/zoom
stops. At each stop, after decode idle, the harness forced GC
(`--js-flags=--expose-gc`) and recorded:

- `performance.memory.usedJSHeapSize` (V8 JS heap only)
- resident tile entries in `renderer.tiles` (ready / empty / total)
- decoded MVT feature count across resident tiles
- cumulative PMTiles HTTP Range request count

## Fixture

`e2e/residency_fixture.py` generates a deterministic synthetic archive
(z3–z10, lon 5.5–10.5 / lat 45.3–48.2, N point features per tile, layer
`place`). It is **not real geographic data** — it exists to give the
renderer enough decoded tiles to exercise its LRU cache (`TILE_CACHE_MAX
= 300`, `renderer/src/engine.js:25`).

| run | features/tile | archive | tiles | sha256 (prefix) |
|-----|---------------|---------|-------|-----------------|
| 1   | 200           | 0.85 MB | 282   | `7388ef280bfff2eb` |
| 2   | 400           | 1.54 MB | 282   | `250ecb13715f049f` |

## Environment

- OS: Windows (Git Bash), Node v24.13.1, Python 3.x `http.server`
- Chromium flags: `--use-angle=swiftshader --enable-unsafe-swiftshader
  --enable-precise-memory-info --js-flags=--expose-gc`
- Viewport 1400×900, app on `http://127.0.0.1:8096`, mock gateway on
  `http://127.0.0.1:8800` (CORS `*`, Range-capable `archive.pmtiles`)

## Reproduce

```bash
cd e2e && npm ci
cd ..
RESIDENCY_FEATURES_PER_TILE=400 node e2e/measure_residency.mjs
# or reuse a fixture: RESIDENCY_FIXTURE=/path/to.pmtiles node e2e/measure_residency.mjs
```

The harness rebuilds `renderer/dist` if missing, generates the fixture
into the temp dir if `RESIDENCY_FIXTURE` is unset, and writes a timestamped
JSON under `benchmarks/results/`.

## Results — run 2 (400 features/tile, extended scenarios)

| stop        | lon/lat/zoom     | heap MB | ready | empty | total | feats  | pmtiles reqs |
|-------------|------------------|---------|-------|-------|-------|--------|--------------|
| initial     | bounds centre z4 | 19.5    | 1     | 34    | 35    | 400    | 37           |
| alps-z6     | 8.0,46.6 z6      | 53.5    | 3     | 67    | 70    | 1,200  | 39           |
| zurich-z8   | 8.54,47.37 z8    | 105.8   | 23    | 77    | 100   | 9,200  | 59           |
| genf-z9     | 6.15,46.2 z9     | 88.5    | 48    | 82    | 130   | 19,200 | 84           |
| milano-z9   | 9.2,45.6 z9      | 104.1   | 57    | 91    | 148   | 22,800 | 93           |
| north-z10   | 8.3,47.9 z10     | 89.4    | 85    | 98    | 183   | 34,000 | 121          |
| west-z10    | 5.9,46.5 z10     | 96.5    | 110   | 103   | 213   | 44,000 | 146          |
| back-z5     | 8.0,46.9 z5      | 19.5    | 111   | 137   | 248   | 44,400 | 147          |
| revisit-z9  | 8.54,47.37 z9    | 86.7    | 129   | 137   | 266   | 51,600 | 165          |
| east-z9     | 10.2,47.6 z9     | 75.5    | 129   | 149   | 278   | 51,600 | 165          |
| south-z10   | 7.0,45.45 z10    | 90.2    | 150   | 150   | **300** | 60,000 | 186        |
| deep-z12a   | 8.5,47.0 z12     | 33.3    | 154   | 146   | **300** | 61,600 | 190        |
| deep-z12b   | 9.0,46.8 z12     | 32.5    | 159   | 141   | **300** | 63,600 | 195        |

Run 1 (200 features/tile, first 9 stops) shows the same shape at roughly
half the heap: peak 85.0 MB, 266 total entries, 25,800 decoded features —
see the JSON artifact.

## Observations (measured, not inferred)

1. **LRU cap is real and enforced.** `renderer.tiles` grew to exactly
   300 entries at `south-z10` and stayed at 300 through `deep-z12b`
   while the ready/empty composition kept shifting (150r/150e →
   159r/141e) and decoded features kept accumulating (60,000 → 63,600).
   Oldest entries — including `empty` markers — are evicted to admit new
   tiles, matching `_evictTilesIfNeeded` in `renderer/src/engine.js`.
2. **Empty tiles consume cache slots.** Viewport tiles outside the
   archive bbox are stored as `{status:"empty"}` and count toward the
   300-entry cap; at `initial` (z4 world view) 34 of 35 entries were
   empty. Off-extent panning can evict real decoded tiles.
3. **JS heap is bursty, not monotonic.** Peak `usedJSHeapSize` ≈ 105.8 MB
   (400 feats/tile) vs 19.5 MB after GC at coarse zooms. Decoded MVT +
   label/layout allocations are collected between stops; the resident
   decoded set (~64k features, 159 ready tiles) sits in a ~30–90 MB band.
4. **PMTiles traffic is small.** 195 HTTP Range requests moved ≈ 0.8 MB
   of archive bytes total (range reads pull only needed tiles/ directories).

## Caveats — read before quoting numbers

- `usedJSHeapSize` covers the **V8 JS heap only**. WebGL buffers,
  textures, glyph atlas bitmaps, and the GPU/compositor processes are
  **not** included; real renderer residency is higher.
- The gateway is a **mock**: one synthetic archive, no raster/DEM tiles,
  no search/routing traffic, no auth, no latency, CORS `*`. Absolute
  numbers do not transfer to live deployments; they evidence the
  renderer's own cache/heap behaviour only.
- The fixture is synthetic points, not the production Natural Earth /
  GeoNames corpus. Feature density per tile is uniform; real tilesets
  are far less uniform.
- SwiftShader software GL inflates frame CPU cost but does not change
  JS-heap accounting; decode-idle waits were used so samples are taken
  after decode drains.
- `performance.memory` requires Chromium; numbers are not comparable
  across browser engines without re-measurement.

## Blocking bug found and fixed during this work

The first harness run could not boot the renderer at all: since
`9db2166` (PR #104, #20 nginx hardening) `renderer/public/index.html`
loaded the import map via `<script type="importmap" src="/importmap.json">`.
**No shipping browser fetches external import maps** (only inline import
maps are implemented), and the deploy CSP `script-src 'self'` forbids
inline ones — so the map shell could not resolve the `earcut` bare
specifier and `window.__meridian.renderer` never initialised. Verified
in Chromium 161: `/importmap.json` is never even requested.

Fix (same PR): `src/geometry.js` now imports the vendored ESM file
directly (`../vendor/earcut.js`); the import-map script tag and
`public/importmap.json` are removed; the hardening test now asserts no
import map exists. `renderer/visual/scene.html` keeps its inline import
map (dev tool, no CSP). This unblocks `e2e/run.mjs`,
`e2e/mock_journey.mjs`, and the Docker/nginx deployment path, none of
which run in CI today.
