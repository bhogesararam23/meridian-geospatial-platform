# GEO-0011 — Engineering decisions and measured trade-offs

## D1 — PMTiles assembly: streaming k-way merge (commit 9cac36d)

**Problem:** `tile_assemble` decoded each partition into a dict and
overwrote `tiles` per partition — only the last zoom survived.

**Options:** (a) decode-all-then-merge (memory O(all tiles)), (b)
k-way merge over sorted streams. Chose (b): partitions are per-zoom
and pmtiles tile_ids are globally ordered by zoom depth, so
concatenating parts in ascending zoom order yields a non-decreasing
tile_id stream. `_merged_part_tiles` enforces the contract: identical
duplicate tile_ids dedup, conflicting payloads and decreasing ids
raise `PermanentError`. Memory is O(#tiles) directory entries only —
payloads spool inside `pmtiles.Writer`.

**Trade-off:** parts must be strictly zoom-ordered; a same-zoom
spatial partition would need tile_id-sorted merge (heapq) — deferred
to M9-E spatial partitioning.

## D2 — Coverage bounds semantics (commit 3414cb9)

Vector `manifest.bounds` = union of tile footprints at the archive's
**finest zoom**, not all zooms. Rationale: z0 ancestor tiles span the
world — an all-zoom union always reports ~world (verified: first
backfill produced ±180°/±85°). Finest-zoom union is the tightest
honest data-extent proxy, padded to tile edges; the `zoom` key is
included so consumers know the quantization. Polar matrices record
`bounds: null` (no WGS84 tile mapping). Raster bounds are asset
footprints (metadata), routing bounds are graph extents — semantics
documented per-family in `catalogue.coverage()` docstring and
PUBLIC_API.md.

## D3 — Raster render bound + gateway timeout (commit ac69686)

Cold-cache COG renders are CPU-heavy (rasterio window read + numpy +
PIL). Unbounded in FastAPI's threadpool → bursts saturated cores and
blew the 30s proxy timeout → gateway 503s. Chose a global
`BoundedSemaphore(MERIDIAN_RASTER_MAX_RENDERS=4)` around
`get_or_render` plus 120s `BIG_READ` for `/v1/raster/tilesets/*`.
Per-key single-flight in `TileCache` already dedupes same-tile
renders; the semaphore bounds *distinct*-tile concurrency. Queueing
is preferred over rejection because renders are idempotent and
cache-populating. NOT a global serialisation — 4 concurrent renders
still proceed; measured need on this hardware, revisit with §11.5
benchmarks.

## D4 — Deploy project isolation (commit 57d8ef4)

`name: meridian-deploy` gives separate containers/networks/volumes —
the previous shared implicit project let `compose up` replace dev
containers and share `pgdata`. Postgres host port default moved
55432→55433 so operator CLI access can't collide with dev PG.
Verified as a true clean install.

## D5 — Migrate race fix (commit 3a2e1ae)

Root cause: postgis docker-entrypoint runs a temp server for initdb
scripts; `pg_isready` (the image healthcheck) passes during that
phase, so `depends_on: service_healthy` can still precede the real
postmaster. Fix is in `cmd_db_migrate` (bounded connect retry,
`MERIDIAN_MIGRATE_WAIT_S`=60s) rather than compose, because the same
race affects any orchestrator and manual runs. `migrate()` also takes
a session-level `pg_advisory_lock` so concurrent migrators serialise
instead of colliding on the `schema_migrations` PK.
