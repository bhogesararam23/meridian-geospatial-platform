# GEO-0006 — Adversarial Review Dispositions

Three structured adversarial review passes examined the M4 implementation
(storage abstraction, decomposed tile workflows, tile serving, and the
original TypeScript/WebGL2 renderer) after Workstreams B–L. Findings
below are grouped by review area; each lists severity, the defect, the
fix, and the regression coverage. Residual risks are stated honestly.

## Review 1 — Geographic & tile correctness

| # | Sev | Finding | Disposition |
|---|-----|---------|-------------|
| 1 | HIGH | `_tiles_for_feature` returned `None` when a feature's bbox spans >4096 tiles (large countries at z≥8) — the feature was **silently absent** from those zoom levels with no record anywhere | FIXED: returns `None` explicitly; both callers (`engine.build_tileset`, `jobs.tile_partition_encode`) count `capped_features` into stats/output. Residual: capped features are still not tiled (needs per-tile spatial index — see Limitations) |
| 2 | MED | Partition part-file decode had no bounds checking — a malformed `MERPT1` artifact could silently truncate tile bytes into the PMTiles archive (checksum only proved the part matched its own recorded hash, not that it was well-formed) | FIXED: `_decode_part` fully bounds-checks header, entry table, per-entry lengths, and trailing bytes; raises `PermanentError` on any malformation |
| 3 | MED | Dynamic `/dynamic/` endpoint had no feature bound — a dense tile could return unbounded MVT payloads | FIXED: `limit` query param (default 50 000, max 200 000) applied via `LIMIT` in the tilespace subquery |
| 4 | MED | Dynamic `ST_Transform` to EPSG:3857 errored on polar geometries ("tolerance condition error") → HTTP 500 | FIXED earlier this milestone: clip to the Mercator latitude band in EPSG:4326 before transforming (`server.py` `band` CTE) |
| 5 | LOW | `matrix.tile_range_for_bbox` uses `int()` truncation — relies on the subsequent `[0, n-1]` clamp for correctness at matrix edges; correct today but fragile | DOCUMENTED; polar matrices bound features coarsely by design |
| 6 | LOW | `matrix_for_feature` routes purely by latitude — a feature spanning the ±85.05° boundary lands entirely in one matrix; the other matrix shows a gap at the seam | DOCUMENTED limitation; mitigated by `arctic`/`antarctic` overlap at ±60°+ latitudes and by the webmerc clip band |

Regression coverage: `tests/test_tile_geom.py` (`PartFileTest` ×5,
`TileFanoutCapTest`), `tests/test_tile_server.py` range/dynamic cases,
`tests/test_tile_jobs_db.py` end-to-end two-worker build.

## Review 2 — Storage, workers & serving

| # | Sev | Finding | Disposition |
|---|-----|---------|-------------|
| 1 | HIGH | `S3Store.get`/`get_range` converted **every** exception into `NotFoundError` — auth failures, network errors, and throttling masqueraded as missing objects, breaking retry classification | FIXED: `_is_not_found` only maps genuine 404/NoSuchKey ClientErrors; everything else propagates |
| 2 | MED | `LocalStore.head` reads and hashes the entire object — O(size) on every HEAD; fine at prototype scale, a liability for GB archives | DOCUMENTED; S3 backend uses `head_object` (no body read) |
| 3 | MED | `S3Store.put` head-first no-op compared only `ContentLength` — a same-size corrupted object at a content-addressed key would pass silently | DOCUMENTED residual; keys embed sha256[:16] so collision requires store-level corruption; acceptable for dev/test, flagged for production hardening |
| 4 | MED | `Range: bytes=-0` parsed as a valid suffix range returning a 206 with `Content-Length: 0` — violates RFC 9110 | FIXED: `_parse_range` rejects `n <= 0`; regression test added |
| 5 | LOW | `ObjectStore.delete` is unrestricted — the "temporary artifacts only" contract is conventional, not enforced | DOCUMENTED; callers are internal build paths |
| 6 | LOW | `LocalStore.put` has no Windows `os.replace` retry — concurrent cross-process puts of the same key can race; content-addressing makes the outcome benign (same bytes) | DOCUMENTED residual |
| 7 | INFO | `activate_tileset` relied on `conn.transaction()` (a savepoint under psycopg3) without an outer commit — activation rolled back on connection close | FIXED earlier: explicit `conn.commit()` added; same pattern audited in `release.activate`/`rollback` — both already commit explicitly |

Regression coverage: `tests/test_storage.py` (local backend +
MinIO-gated S3), `tests/test_tile_server.py` (`bytes=-0` → 416).

## Review 3 — Renderer correctness, licensing & security

| # | Sev | Finding | Disposition |
|---|-----|---------|-------------|
| 1 | HIGH | No geometry-type guard in `_emitFeature` — a `line` layer fed polygon features silently drew ring outlines; `circle`/`symbol` on polygons emitted garbage anchor points | FIXED: type guard maps fill→POLYGON, line→LINESTRING, circle/symbol→POINT; mismatches are skipped |
| 2 | HIGH | `tileIdToZxy` used `Math.clz32(3*id+1)` — wrong for any id ≥ 2³², i.e. **all tiles above ~z10**; also `zxyToTileId` allowed z≤31 producing ids >2⁵³ that silently lose precision | FIXED: exact `toString(2)` bit-length + safe-integer guard; both directions reject z>25 (well above the z≤14 matrix max) |
| 3 | MED | `npm test` script (`node --test test/`) failed with MODULE_NOT_FOUND — directory-arg discovery is unreliable across Node versions/platforms | FIXED: script is now `node --test` (auto-discovery); 27 tests pass |
| 4 | MED | Tile "waiting" state race: tiles marked waiting before `PMTilesReader.open` resolved were never retried — first frames could stay blank | FIXED earlier: waiting tiles are re-queued until the reader resolves |
| 5 | LOW | `pb.js` varint accumulates in float64 — MVT ids/values >2⁵³ lose precision (feature ids are decorative; values are small) | DOCUMENTED limitation |
| 6 | LOW | `LocalStore`/demo serve with `Access-Control-Allow-Origin: *` — acceptable for local dev, must be scoped before any shared deployment | DOCUMENTED |
| 7 | INFO | Licensing audit: earcut vendored with ISC LICENSE; glyph font is hand-authored public-domain 5×7; no external tile/style/font/CDN fetches in the render path — the renderer is fully self-contained | VERIFIED |

Regression coverage: `renderer/test/pmtiles.test.mjs` (zoom-bound
rejection), full `node --test` suite (27 tests), golden software
rasterizer test, real-archive decode tests.

## Residual risks (honest list)

- **Capped features**: features spanning >4096 tiles at a zoom are
  skipped and now *counted*, but still absent. Correct fix is a
  per-feature spatial index or recursive quadtree descent — deferred.
- **Dynamic endpoint schema divergence**: `/dynamic/` emits all features
  into a single MVT layer named by the `layer` path param, while static
  tiles group by `entity_class`. Property allowlist parity is not yet
  implemented (dynamic rows carry `entity_id` only).
- **Polar seam**: `matrix_for_feature` assigns each feature wholly to
  one matrix by latitude; features crossing ±85.05° are clipped in
  webmerc and absent from the polar matrix's coverage band logic.
- **S3 put verification** compares size only on the idempotent path.
- **Renderer**: no HiDPI tuning beyond `devicePixelRatio`, no texture
  atlasing for glyphs (immediate-mode quads), z≤25 tile-id bound.
