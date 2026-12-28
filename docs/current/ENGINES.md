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

`RANKING_VERSION` is `1.5`. Multi-token queries must cover distinctive tokens; reverse prefix matching is limited to single-token queries. A comma-separated qualifier such as `Bergen, Noord-Holland` is administrative context: retrieval uses the place text, and hits that do not match the qualifier are dropped. Cross-source province codes are not assumed equal; a shared municipality `admin2_code` already stored on the documents may keep both. A locality alias such as `Den Haag` resolves through indexed place names to that municipality code. Blank GeoNames `admin1_name` / `admin2_name` values may be filled at index-build time from acquired `admin1CodesASCII.txt` / `admin2Codes.txt` when `MERIDIAN_GEONAMES_ADMIN1_CODES` / `MERIDIAN_GEONAMES_ADMIN2_CODES` point at those files. Existing names are not overwritten. Code `00` stays blank. Unnamed entities, including BGT building footprints, are omitted from the search generation. Ranking 1.5 handles homonyms: when an exact alias belongs to a place whose source records at least 100,000 people, exact matches in the same country with no recorded population (localities, neighbourhoods, POIs) drop to alias parity, shown as the negative `unpopulated_homonym` signal. The order changes only if a place with a recorded population then comes first. A source alias that is wrong, or that names a containing municipality, can therefore win over a small place of that name.

Autocomplete orders names that start with the typed text before names where a later word does. Within each group it sorts by log10 of the population, plus 1 when the typed text is the whole name and 1 more when that name belongs to a settlement. Aliases of up to three ASCII letters get no such credit, because they are usually transport codes. Federated results use the same key (`suggestion_order` in `meridian/search/rank.py`).

Independent evaluation uses `meridian/search/independent_eval.py` and the frozen fixtures `fixtures/eval/independent_places_v1.json`, `independent_places_v2.json`, and `independent_places_nl.json`. `evaluate_search(..., regions=["GR"])` scores only those countries' positive and unavailable-coverage cases, and still scores every negative case. A region-filtered score is not a global accuracy claim. Source-derived golden sets remain regression fixtures.

Independent entity-resolution evaluation uses `meridian/match/independent_eval.py` and `fixtures/eval/independent_er_v1.json`. That fixture is not the GEO-0005 Springfield golden world and is not sampled from `candidate_matches`. Cross-script misses are reported. Matcher thresholds are not tuned on this set. Measured on scratch PostGIS `meridian_test` on 2026-12-27: 12 positives / 2 negatives, candidate precision 0.75, recall 1.0, strong false positives 0, auto-merge allowed 0. Cross-script positives matched as `probable_match`. Paris homonyms also emitted an ambiguous candidate for the other city. This is not a global ER accuracy claim.

Snapshot freshness (`meridian/freshness.py`) reads both bulk manifests (`requested_url`, `blob_sha256`) and OGC API Features manifests (`source_url`, `blob.sha256`). OGC size comparison uses `raw_response_bytes` when that is the length of the probed page. Missing probes stay unknown. Probes send HEAD first. HEAD 404, 403, 405, or 501 falls back to a streamed GET `Range: bytes=0-0` without reading the body. A URL that is missing on both methods stays unavailable. PDOK BGT items URLs answered HEAD 404 and GET 200 on 2026-12-27.

### Measured on the local pilot

Harness: `benchmarks/load_m9.py`. Database: `meridian` on port 55432, 51,246 entities. Duration 20 seconds. Levels 1, 4, and 8. Ports 8811, 8794, 8788. Zero request errors in both files.

| Run | File | Gateway search, concurrency 8 |
| --- | --- | --- |
| Before the gateway closed its database connection first | `benchmarks/results/load_m9_geo0013.json` | 11.1 req/s, p50 574 ms, p95 1,317 ms, p99 1,602 ms |
| After `017ee81` | `benchmarks/results/load_m9_geo0013_after.json` | 15.9 req/s, p50 464 ms, p95 642 ms, p99 819 ms |

Direct search, which does not send the API key, was faster than the gateway in both runs. At concurrency 1 it was also slower in the second run (12.1 req/s then 7.8 req/s), so the host was not identical. Autocomplete at concurrency 4 fell from 17.4 to 8.9 req/s. Search SQL was not changed.

Windows has no `/proc`. Postgres proportional-set size in those JSON files is 0. Host CPU counters are null.

## Data quality

`meridian/quality/engine.py` runs deterministic rules over each extraction run and stores the outcome of each one. `RULES_VERSION` is `1.1`, which adds `spatial_outlier`: a warning that lists records lying more than one full body-width (at least 5 degrees) beyond the 1st to 99th percentile of the run on either axis. Runs with fewer than 100 located records are not checked. The rule never rejects, moves, or drops a record, because a distant coordinate can be real remote territory as well as a source error. Published bounds therefore still include such records. Runs assessed under `1.0` are not re-assessed.

## Routing

`meridian/routing/engine.py` `RoutingGraph` loads one generation and runs A*. Alternatives are in `meridian/routing/alternatives.py`. Direction `oneway = 'unknown'` is routed both ways. The code does not invent one-way restrictions.

The active local generation is `census-tiger-line` id `8bfb4d19-fbca-460b-a47a-78735c7d1109`: 167,746 nodes, 334,879 edges. Edges remain rows in `routing_edges`. A content-addressed `.mrgpkg.json.gz` for that generation is published in the object store and referenced from `stats.package` (key only — not JSONB graph payload). Offline load/route over that package was measured 2026-12-13.

Optional compute path (default off): export the package to `MRGBIN01` (`benchmarks/export_mrgbin.py`), then set `MERIDIAN_RUST_ROUTER=1` and `MERIDIAN_MRGBIN` so `OfflineRoutingService.route` searches via `meridian-geo edge-route-bin-server` and assembles geometry in Python. Response includes `router: rust_mrgbin` and a warning. Warm DE mean route ~0.076 s vs ~0.344 s Python (`rust_router_vs_offline_de_2026-12-13.json`). Gateway package serve still requires `MERIDIAN_ROUTING_FROM_PACKAGE=1` separately.

HTTP (`meridian/routing/server.py`): `/v1/routing/route`, `matrix`, `nearest`, `isochrone`, `map-match`, `profiles`, `graphs/active`.

A statewide alternative-route latency of about two seconds was discussed in GEO-0013 and was not re-measured on 2026-12-13.

## Tiles

`BUILD_VERSION` is `1.4` in `meridian/tile/engine.py` (canonical MVT property key order, plus `population` and GeoNames `feature_code` for label collision). Oversized lines and polygons are clipped or rejected. They are not replaced with centroid points.

Spatial units (`meridian/tile/spatial.py`): zooms below the index zoom (3) are one unit. Higher zooms are one unit per occupied parent cell. Partition idempotency keys include `ENCODE_EPOCH` (`disk-spool-1`) and the parent `build_key` so a spool change or a later zoom-set rebuild does not replay an earlier partition whose input differs. If the default `{release_key}-{matrix}` tileset already exists with a different zoom range, the planner publishes under `{release_key}-z{min}-{max}` instead of overwriting the earlier archive. If that default key exists with a missing or different `build_version`, the planner publishes under `{release_key}-b{BUILD_VERSION}`. Registration still refuses a different archive sha under one key.

### Local archives

| Key | Status | Tiles | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| `rel-m5-pilot-01-adr0016-webmerc` | active | 459, zooms 0–7 | 18,172,567 | `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9` |
| `rel-m5-pilot-01-spool-webmerc` | built, not activated (BUILD 1.2) | 459 | 18,080,848 | `30c1c5cca9c2a589f60e086c3eda713b000dada845e902066d7a1f88fc1f003f` |
| `rel-m5-pilot-01-spool13-webmerc` | built, not activated (BUILD 1.3) | 459 | 18,080,848 | `b33c8ed02a2275ed028fbe84ba12bd8ce84622d259d737dc6fed9d03f123432c` |
| `rel-m5-pilot-01-spool13r-webmerc` | built twin (same artifact) | 459 | 18,080,848 | `b33c8ed02a2275ed028fbe84ba12bd8ce84622d259d737dc6fed9d03f123432c` |

Decoded MVT matches the active archive on all 459 tiles; compressed
payloads do not (property key order). spool12↔spool13 tile payloads are
byte-identical. Candidates remain `built`. Details:
`docs/engineering/SPOOL_BYTE_IDENTITY.md`.

## Raster

`meridian/raster/` registers COGs, serves tiles, and can compute indices. A Sentinel-2 scale and offset review against the official product metadata was not completed in this documentation pass. Do not treat a published layer list as global terrain. The local coverage text in the renderer reports the layers the catalogue actually returns.

## Native research compute (opt-in; excluded from product image)

| Binary | Role | Production default |
| --- | --- | --- |
| `native/rust/meridian-geo` | Sphere kernels (haversine, bearings, densify, track, webmerc, PIP, terrain, mrgbin route, …); **89** lib tests | Off — research / CLI / opt-in router |
| `native/go/meridian-acquire` **0.1.10** | CAS publish + SSRF-safe HTTPS + verify/stat/has/purge_tmp/list/inventory | Off — `MERIDIAN_ACQUIRE_USE_GO` |
| `native/go/meridian-hash` | Streaming SHA-256 | Used by acquire; Python hashlib retained |

Evidence and migration status: `docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`, `docs/engineering/NATIVE_KERNEL_DISPOSITION.md`, `ENGINEERING_STATE.md`. Product image exclusion and promote/sunset policy: ADR-0019. Do not enable production flags without owner review.

## Renderer

`renderer/src/main.js` is WebGL2. It loads PMTiles from the gateway. Search, saved places, and directions do not require a successful tile decode. Share URLs do not include an API key (`renderer/src/session.js`). The renderer starts at most four tile loads at once (`TILE_LOAD_CONCURRENCY`) so a full viewport of range reads does not starve geocode. Geocode and autocomplete abort after 20 seconds.

Tile geometry is built once per tile, style layer and scale, and freed when a frame does not use it. Panning reuses it; a zoom change rebuilds it. Points without a stroke are drawn as instances of one circle. `renderIfNeeded()` skips the draw when the camera, tiles, overlays and layer visibility are unchanged; call `render()` after editing `style` directly.

Tiles carry every place at every zoom, so a country view at low zoom still considers every label. On the Japan opening view (103,767 labels, software rendering) a pan took about 20 ms and a zoom step about 0.35 s. Thinning places at low zooms would change map content and has not been decided.
