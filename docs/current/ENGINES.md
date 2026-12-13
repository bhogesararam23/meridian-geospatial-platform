# Search, routing, tiles, and raster

**Purpose:** State what each engine does and which measurements exist.

**Last verified:** 2026-12-13.

## Search

`meridian/search/` builds a generation from a release (`search/index.py`, `search/jobs.py`). Queries use Postgres trigram and full-text indexes plus PostGIS (ADR-0012). The HTTP surface is `meridian/search/server.py`:

- `GET /v1/search`
- `GET /v1/autocomplete`
- `GET /v1/geocode/forward`
- `GET /v1/geocode/structured`
- `GET /v1/geocode/reverse`
- `GET /v1/indexes` and `GET /v1/indexes/active`

Country pruning uses alpha-2 codes. A name or an alpha-3 code does not prune generations by itself (`meridian/search/service.py`).

### Measured on the local pilot

Harness: `benchmarks/load_m9.py`. Database: `meridian` on port 55432, 51,246 entities. Duration 20 seconds. Levels 1, 4, and 8. Ports 8811, 8794, 8788. Zero request errors in both files.

| Run | File | Gateway search, concurrency 8 |
| --- | --- | --- |
| Before the gateway closed its database connection first | `benchmarks/results/load_m9_geo0013.json` | 11.1 req/s, p50 574 ms, p95 1,317 ms, p99 1,602 ms |
| After `017ee81` | `benchmarks/results/load_m9_geo0013_after.json` | 15.9 req/s, p50 464 ms, p95 642 ms, p99 819 ms |

Direct search, which does not send the API key, was faster than the gateway in both runs. At concurrency 1 it was also slower in the second run (12.1 req/s then 7.8 req/s), so the host was not identical. Autocomplete at concurrency 4 fell from 17.4 to 8.9 req/s. Search SQL was not changed.

Windows has no `/proc`. Postgres proportional-set size in those JSON files is 0. Host CPU counters are null.

## Routing

`meridian/routing/engine.py` `RoutingGraph` loads one generation and runs A*. Alternatives are in `meridian/routing/alternatives.py`. Direction `oneway = 'unknown'` is routed both ways. The code does not invent one-way restrictions.

The active local generation is `census-tiger-line` id `8bfb4d19-fbca-460b-a47a-78735c7d1109`: 167,746 nodes, 334,879 edges. Edges remain rows in `routing_edges`. A content-addressed `.mrgpkg.json.gz` for that generation is published in the object store and referenced from `stats.package` (key only — not JSONB graph payload). Offline load/route over that package was measured 2026-12-13.

Optional compute path (default off): export the package to `MRGBIN01` (`benchmarks/export_mrgbin.py`), then set `MERIDIAN_RUST_ROUTER=1` and `MERIDIAN_MRGBIN` so `OfflineRoutingService.route` searches via `meridian-geo edge-route-bin-server` and assembles geometry in Python. Response includes `router: rust_mrgbin` and a warning. Warm DE mean route ~0.076 s vs ~0.344 s Python (`rust_router_vs_offline_de_2026-12-13.json`). Gateway package serve still requires `MERIDIAN_ROUTING_FROM_PACKAGE=1` separately.

HTTP (`meridian/routing/server.py`): `/v1/routing/route`, `matrix`, `nearest`, `isochrone`, `map-match`, `profiles`, `graphs/active`.

A statewide alternative-route latency of about two seconds was discussed in GEO-0013 and was not re-measured on 2026-12-13.

## Tiles

`BUILD_VERSION` is `1.2` in `meridian/tile/engine.py`. Oversized lines and polygons are clipped or rejected. They are not replaced with centroid points.

Spatial units (`meridian/tile/spatial.py`): zooms below the index zoom (3) are one unit. Higher zooms are one unit per occupied parent cell. Partition idempotency keys include `ENCODE_EPOCH` (`disk-spool-1`) so a spool change does not replay pre-spool parts.

### Local archives

| Key | Status | Tiles | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| `rel-m5-pilot-01-adr0016-webmerc` | active | 459, zooms 0–7 | 18,172,567 | `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9` |
| `rel-m5-pilot-01-spool-webmerc` | built, not activated | 459, same zoom counts | 18,080,848 | `30c1c5cca9c2a589f60e086c3eda713b000dada845e902066d7a1f88fc1f003f` |

Decoded MVT matched on all 459 tiles. Compressed protobuf bytes matched on none. The candidate was left `built`. HTTP range against the tile server returned `206` with `bytes 0-15/18080848`. The renderer at zoom 4 decoded 12 tiles from the candidate archive (`benchmarks/results/tile_spool_candidate.json`).

The build used 4 workers, 256 seconds, and a peak process RSS of 967 MB. Feature reads summed to 102,492 because each of the 51,246 entities is read in the coarse unit and again in its cell.

## Raster

`meridian/raster/` registers COGs, serves tiles, and can compute indices. A Sentinel-2 scale and offset review against the official product metadata was not completed in this documentation pass. Do not treat a published layer list as global terrain. The local coverage text in the renderer reports the layers the catalogue actually returns.

## Renderer

`renderer/src/main.js` is WebGL2. It loads PMTiles from the gateway. Search, saved places, and directions do not require a successful tile decode. Share URLs do not include an API key (`renderer/src/session.js`).
