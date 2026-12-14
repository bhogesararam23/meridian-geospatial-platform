# GEO-0009 — Adversarial Reviews (raster subsystem, workstreams H–M)

Scope: `meridian/raster/*`, migration 0012, `tests/test_raster.py`,
`benchmarks/pilot_raster.py`, `renderer/src/main.js` raster wiring.
Prior milestone reviews live in GEO-0004…GEO-0008 task folders.

## Review R1 — raster service/server correctness & security (2026-12-03)

Method: line-by-line read of service.py, server.py, cog.py, jobs.py,
stac.py, model.py against AGENTS.md §4–§6 and the M7 packet.

### Findings and dispositions

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| R1-1 | HIGH | `get_tileset(key)` with no generation returned highest generation regardless of status — a `built`/`retired` newer generation would shadow the `active` one; tile endpoint would then 409 or serve retired config. | FIXED — ORDER BY `(status='active') DESC, generation DESC`. Test: tileset generation lifecycle test exercises retire/activate. |
| R1-2 | MEDIUM | `_remote_size` estimated uncompressed pixels (`w*h*bands`), not file bytes — a large compressible remote could bypass `MAX_INGEST_BYTES` and force a full download in `_download_bounded`. | FIXED — HTTP HEAD Content-Length first for `/vsicurl/http(s)`; pixel estimate only as last resort, documented. |
| R1-3 | MEDIUM | Tile render path performs a windowed rasterio read per request with no cache — trivial DoS amplification at scale. | ACCEPTED for pilot; recorded as production gap (needs tile cache/CDN layer). Bounds+zoom guards and MAX_TILE_PX cap limit per-request cost. |
| R1-4 | LOW | `register_tileset` accepts arbitrary band indexes; out-of-range indexes surface as 500 not 422. | ACCEPTED — rasterio error is honest; revisit if API hardens. |
| R1-5 | LOW | Colormap ramps are a small built-in dict; unknown names silently fall back to gray. | ACCEPTED — documented; style-level colormap spec deferred to L. |
| R1-6 | INFO | SSRF boundary verified: tile server resolves only DB-registered `cog_locator`s; ingest sources are operator-supplied (CLI/workflow), never client input. `gdal_path_for_source` restricts remote schemes to https/http + /vsi passthrough. | VERIFIED. |
| R1-7 | INFO | Idempotency verified: `(asset_key, version)` and `(tileset_key, generation)` conflicts return existing rows; differing sha256 on replay refuses overwrite (test-covered). | VERIFIED. |
| R1-8 | INFO | Licence lineage preserved: `licence_domains` + `attribution` carried into raster_assets and STAC items; pilot datasets both `open` domain with attribution strings. | VERIFIED. |

### Residual risks
- No raster tile cache — see R1-3.
- `/vsicurl` remote ingest depends on GDAL HTTP range support; JP2 sources (Sentinel-2 on Element84) read fine in pilot but JP2OpenJPEG driver availability is wheel-dependent — recorded in RESULTS_M7.
- `terrarium` format assumes single-band float elevation; multi-band terrarium requests return 422 via `_bands_to_image` None path.

## Review R2 — renderer raster/hillshade integration (2026-12-03)

Scope: `renderer/src/main.js` raster wiring, `renderer/src/hillshade.js`,
`engine.js` raster/dem source paths, raster tileset listing contract.

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| R2-1 | LOW | `GET /v1/raster/tilesets` did not return `attribution`; the demo fell back to the internal `asset_key`, which is not a licence-correct credit string. | FIXED — service joins `raster_assets.attribution`; 16/16 raster tests still green; commit `9f84c5e`. |
| R2-2 | LOW | Demo style sets raster `minzoom:0/maxzoom:14` literals instead of the tileset's own min/max when present in `rt` (it does pass `rt.min_zoom` into the *source*, but layer-level minzoom/maxzoom are hardcoded). | ACCEPTED — source-level zoom bounds still gate tile requests; layer bounds only affect draw order/culling. Recorded for L polish. |
| R2-3 | INFO | Raster fetch failure degrades gracefully (`try/catch`, empty list) — vector basemap unaffected when :8792 is down. Verified by code path; live check during gateway smoke (raster family proxied 200). | VERIFIED. |
| R2-4 | INFO | Hillshade correctness fixes from the §7 audit (latitude-aware ground resolution, nodata alpha masking, Web-Mercator pixel size) are covered by `hillshade.test.mjs` golden tests; renderer suite 42/42 green. | VERIFIED. |
| R2-5 | LOW | `?raster=` selector accepts arbitrary keys — a typo silently yields no raster layers rather than a warning. | ACCEPTED — dev-grade UX; style spec v2 (L) can add validation surfacing. |

### Residual risks (carried to R3)
- Raster tiles are uncached windowed reads (R1-3) — production needs a
  tile cache/CDN; gateway adds a hop but does not cache either.
- Browser-validated raster overlay not yet exercised end-to-end in a
  real browser session (engine paths unit-tested only).

## Review R3 — final integrated pass (2026-12-03)

Scope: cross-cutting — gateway (GEO-0010) + raster + tile + search +
routing + renderer, migration chain 0012/0013, licence lineage.

| # | Severity | Finding | Disposition |
|---|----------|---------|-------------|
| R3-1 | MEDIUM | Gateway-owned `/v1/data/releases/{key}` returns `artifacts[].locator`-free download URLs, but `download_artifact` resolves `release_artifacts.locator` server-side via `read_ref` — verified no locator/stack trace leaks in responses; upstream proxy sanitizes error bodies to the public error model. | VERIFIED by live smoke (`/v1/data/*` 200s; error bodies contain only code/message/request_id). |
| R3-2 | MEDIUM | `dataset_releases.release_id` (text, canonical registry) and `releases.release_id` (uuid, M5 publication) are different namespaces — an earlier join `dr.release_id = r.release_id` was a type error and semantically wrong. | FIXED — `list_datasets` counts `dataset_releases` rows per dataset; publication releases surfaced separately via `/v1/data/releases`. |
| R3-3 | LOW | `httpx.AsyncClient.send()` does not accept `timeout=` in httpx 0.28 — initial proxy implementation 500'd all proxied families. | FIXED — timeout passed via request `extensions`; all families verified live through :8800. |
| R3-4 | LOW | `/v1/indexes*` maps to the search upstream but has no `search:read` scope entry in `FAMILY_SCOPE` (`required_scope` returns None → any valid key passes). Search index metadata is low-sensitivity, but scope coverage is incomplete. | ACCEPTED — documented; add `indexes: indexes→search:read` mapping when the family is productised. |
| R3-5 | INFO | Rate-limit fixed windows allow ~2× burst at boundaries (ADR-0015 documented); counters are Postgres upserts — no read-modify-write race; verified allow→deny at limit in `test_gateway.py`. | VERIFIED. |
| R3-6 | INFO | Licence lineage end-to-end: dataset card `licence`/`licence_domain` → raster_assets `licence_domains`+`attribution` → tileset listing attribution → style source attribution; STAC items carry the same. Pilots both `open` domain. | VERIFIED. |
| R3-7 | LOW | Gateway styles reference the *internal* tile path `/v1/tiles/{key}/archive.pmtiles` — correct through the gateway origin, but a style document fetched and used against a different origin would break. | ACCEPTED — styles are served by the gateway itself; document is origin-relative by design. |

### Residual risks for production
- No raster/vector tile cache at any layer (R1-3); gateway proxies
  every tile request to upstreams.
- `api_usage_events` unbounded growth — retention/partition job is an
  ops task (ADR-0015).
- JS/TS SDK not provided; Python client only (`meridian.gateway.client`).
- Browser E2E of raster+hillshade overlay pending (unit-tested only).
