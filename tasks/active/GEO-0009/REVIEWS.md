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

## Review R2 — pending (renderer raster/hillshade integration, workstream L/M polish)
## Review R3 — pending (final integrated pass before handoff)
