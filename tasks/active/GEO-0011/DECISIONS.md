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

---
# Session 3 decisions (continuation run)

## D6 — Bulk staging: immutable tier, cursor in the same transaction as the batch

**Problem:** the row adapter materialises every record in a list and
issues per-row inserts; allCountries.txt is 13.5M rows.
**Chosen:** `meridian/ingest/geonames_bulk.py` streams the archived zip
(hash-verified first), batches rows (default 20k) through `COPY` into a
temp table, then `INSERT … ON CONFLICT DO NOTHING` into the existing
`source_records` idempotency key; `ingest_checkpoints.lines_done` is
updated in the same transaction and **committed per batch**.
**Rejected:** (a) per-row `record_source_record` (≈ days at 13M rows,
measured throughput of the governed path is ~120 rows/s); (b) mutating
`source_records` to attach alt names (immutability trigger forbids it and
it would break provenance); (c) a single big transaction (no resume).
**Evidence:** 13,484,704 rows staged at ~20–30k rows/s (incl. a
`kill -9` at line 940,000 and a clean resume), independent `wc -l` matches.
**Bug caught by test:** `conn.transaction()` is only a savepoint inside
psycopg's implicit outer transaction; without an explicit commit per batch
a failure discarded all progress. A negative control confirms the test
fails without the commit.

## D7 — Promotion is region-bounded and goes through the governed stages

13.5M canonical entities through proposal→verdict→policy is not feasible
(~8 ms/entity in `decide` alone) and not wanted — only promoted regions are
served. `promote_region` derives a region-scoped *staged* view (adapter id
`geonames-staged:<region_key>`, alt names attached set-based) and then runs
the unchanged map→match→quality→propose→verify→decide stages, so rights and
policy gates still guard every canonical write.
**Scoping bug found live:** downstream stages scope by `(dataset, snapshot,
adapter, adapter_version)`; regions shared all four, so each regional
workflow re-processed every other region. Fixed by the region-specific
adapter id (regression test). Orphan derived rows from the cancelled first
attempt remain (the immutability trigger forbids deletion) and are inert.

## D8 — Compact DB manifest above a size threshold

`releases.manifest` is jsonb (hard cap 256 MiB). A 114,631-entity release
failed to insert. The full manifest was already a content-addressed
artifact, so above `MERIDIAN_RELEASE_INLINE_MANIFEST_MAX` (64 MiB) the DB
row holds a compact manifest (entity ids, geometry-version selection
fields, licence, versions, exports) plus `manifest_storage{locator,sha256}`.
Small releases are byte-for-byte unchanged. A manifest that cannot fit even
compacted raises an explicit "partition the release" error.

## D9 — Regional search generations

Scope on each generation; one active per scope (DB unique index); activation
refuses country overlap with other active generations (a `global`
generation overlaps all) under an advisory lock; default query federates all
active generations (merge by score / distance), `?region=` pins one. A single
active generation behaves exactly as before (62 pre-existing search tests
unchanged). **Trade-off:** federation fans out sequentially (p50 156 ms with
7 regions vs routed mode); parallel fan-out and generation pruning by
query-script/country are listed as follow-ups.

## D10 — Measured coverage index instead of bbox coverage

Bbox-derived coverage counts every cell of a country's bounding box. The new
index bins the **actual points** (5.78M staged promotable features, every
active search generation) into Web-Mercator cells with country attribution,
persisted and derivable to coarser zooms by summation. "Served" is measured
per (cell, country) as `min(staged, served)`. Out-of-range latitudes are
counted, never dropped. The old grid/gaps endpoints stay (flagged as
conservative).

## D11 — Freshness is anchored to the archived snapshot; automation stops at staging

Landing-URL fingerprints cannot detect change for GeoNames. Each archived
snapshot's own URL is compared to the acquired size/time. A changed snapshot
yields a plan; only `refresh_snapshot` (acquire→stage→reconcile) is
automated. Promotion, release and activation are explicit, **non-automated**
steps (asserted in a test) so an upstream change can never silently alter
served data.

## D12 — Ranking 1.1: exact-name feature prior

Measured defect (golden set): admin regions outranked cities on shared alt
names. Applied the already-declared `feature_prior` weight (5.0) only on
exact-name matches to locality/neighbourhood/country. No weight tuned.
hit@1 66.8% → 76.7% on the unchanged golden set. **Caveat:** the golden set
is derived from the same GeoNames data, so this is not an independent
generalisation measurement.

## D13 — `migrate()` lock is transaction-scoped

The session-level advisory lock from D5 was never released by long-lived CLI
processes (`workflow run --daemon`), hanging every later CLI call. Now
`pg_advisory_xact_lock`, table creation and applied-set read inside the lock,
`migrate()` ends its own transaction. Supersedes the lock mechanism in D5
(the connect-retry half of D5 stands).

## D14 — Region packages are spatial subsets with content-identity staleness (M9-K)

`.mrregion` 2.0 copies only the PMTiles tiles whose bounds intersect the
region (bytes verbatim; header/metadata rewritten with the source sha256) and
windows the COG. A region release is stale when the source *content* it was
cut from is no longer active (sha present among active tilesets/rasters), not
when a tileset key changes — a rebuild that yields identical bytes must not
invalidate regions.

## D15 — Cache the pyproj transformer per thread (M9-E)

Transformer construction (4.2 ms) per feature dominated tile preparation.
Cached per thread (not a shared `lru_cache`: pyproj transformers are not
thread-safe). Output verified byte-identical on the real release.

## D16 — Licence admission is per unit, fail-closed, from declared metadata (M9-B)

When a dataset's licence varies per unit the dataset card is not evidence.
Each unit is classified from its publisher-declared licence against an
explicit allowlist; OSM lineage overrides the licence text (ADR-0008);
ShareAlike is never read as attribution; a detail that contradicts the
declared licence quarantines the unit. Only a unit with a latest `admitted`
row can pass the acquisition gate. Alternative considered: trusting the
dataset-level CC BY claim — rejected, it was false for 98 of 198 units.
Limitation: rule-based, not legal review (recorded as the method on each row).

## D17 — Spectral indices fail closed on inconsistent scale/offset (M9-I)

A raster derived from declared metadata that the pixels contradict looks
plausible and is wrong. `compute_index_cog` raises `OffsetInconsistent` when
> 10 % of usable pixels have negative reflectance; an analyst may override with
an explicit offset, recorded in the asset metadata with the reason. Negative
reflectance is masked (not clamped) so the ratio is mathematically in [-1, 1].

## D18 — Raster workflow stages merge prior outputs (M9-I)

The engine passes each stage only the workflow input; earlier results arrive
in `ctx.prior_outputs`. Raster stages now overlay completed outputs on the
input (`jobs._inp`). Alternative (changing the engine to chain outputs) was
rejected: every other pipeline already reads `prior_outputs` explicitly.

## D19 — Tile reads use Web Mercator parent cells (M9-E, ADR-0016)

**Accepted for the tile pipeline only.** ADR-0005 (H3/S2 physical
partitioning) stays deferred. Release features are streamed into NDJSON
bins at Web Mercator z3, the same quadtree the encoder addresses. A
finer zoom reads one cell. Zooms 0–2 stream every bin one feature at a
time because those zooms have no smaller owner. PostGIS window queries
were rejected: a tile build is a function of the pinned release artifact,
not live canonical rows. H3/S2 was rejected here because it would freeze
the decision ADR-0005 postponed.

Oversized lines and polygons are clipped or simplified. If they still
exceed the tile or vertex budget, or simplification would collapse them
to a point, they are rejected with a reason. Centroid substitution is
removed (`BUILD_VERSION` 1.2).

Evidence so far is synthetic: 20,000 features, 3.5 MB JSON, `tracemalloc`
peak 22.3 MB (`json.loads`) vs 199 KB (stream). The pilot release was
**not** rebuilt (no PostGIS in this session).

## D20 — Search fan-out is pruned and capped; key checks are cached (M9-G/N)

An ISO alpha-2 `country` skips regional generations whose
`scope_countries` does not contain it. Names and alpha-3 codes do not
prune. Unfiltered federation uses at most 4 fresh connections, and only
when the caller's connection is idle, so an open transaction still sees
its own writes. A failure on a dedicated connection yields
`partial regional failure` and keeps the other regions' hits. The
caller's connection still raises.

Successful API-key lookups are cached for `MERIDIAN_AUTH_CACHE_TTL_S`
(default 2). `revoke_key` drops the entry in-process immediately. A key
revoked by SQL outside that function is stale for at most the TTL.
Failures are not cached. Rate limits and usage inserts still hit the
database. Labelled metrics stop accepting new series after 256 per name.
