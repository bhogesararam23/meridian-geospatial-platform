# ADR-0016 — Tile-build spatial read units

- **Status:** accepted for tile-build processing only (2026-12-06). This does **not** accept a canonical table, Parquet, or entity-resolution partition scheme. ADR-0005 remains deferred for that decision.
- **Date:** 2026-12-06
- **Decision owner:** GEO-0011 continuation (owner mandate: evaluate alternatives and record the choice before changing the tile-read architecture)
- **Related tasks:** GEO-0011 M9-E; ADR-0005; ADR-0010

## Context

Each tile partition loaded the release GeoJSON with `json.loads` and kept the whole feature collection. On the M9 pilot that artifact is about 90 MB and partition workers were measured near 700 MB RSS. The collection is one JSON document, so every zoom paid the same parse. Oversized lines and polygons were then replaced by a centroid point (`_degraded_point_entry`), which publishes a different geometry type without failing the build.

ADR-0005 defers H3 versus S2 for physical storage. The tile pipeline does not need that choice: tiles are already addressed on the Web Mercator quadtree, and the source of a tile build is an immutable release artifact, not a live canonical table.

## Requirements and constraints

- A partition must not materialize the entire release as a DOM.
- Features that meet several cells are tiled once per owned tile, not dropped and not double-published.
- Antimeridian parts must not be treated as a world-sized bbox.
- Geometry type is preserved. A line or polygon is not replaced by a point.
- If a feature cannot be clipped inside the tile and vertex budgets, the build records a reason and emits nothing for it.
- Output stays deterministic. Retries reuse content-addressed bins and parts.
- No new native grid library. ADR-0005 is unchanged.

## Options considered

### Option A — Query canonical geometry from PostGIS per tile window

The database already has a GiST index. A partition could `ST_Intersects` its window.

Rejected for this pipeline. Tile bytes are defined as a pure function of a pinned release artifact (GEO-0006). Reading live canonical rows would let a later edit change a rebuild of an old release, and it would not help a worker that is given only the artifact.

### Option B — Adopt H3 or S2 as the tile-build partition key

ADR-0005 already records that both grids meet the geometric requirements and that a planet-scale PostGIS prototype has not been run. Choosing one here would freeze a storage key the ADR explicitly postponed, and it would add a dependency the tile matrix does not use.

### Option C — Parent Web Mercator cells as NDJSON bins

Stream the release. Write each feature into the index-zoom cells its projected parts meet (`INDEX_ZOOM = 3`). A partition for a finer zoom reads one cell and emits only tiles inside that cell. Zooms coarser than the index have a single owner (the zoom itself) and stream every bin, one feature at a time. Assembly merges parts with a tile-id heap, because cells of one zoom interleave.

### Option D — Keep the full parse and only cache the projected transformer

The transformer cache (DECISIONS D15) already removed the 645 s constant. It does not bound memory.

## Decision

**Accepted for tile builds:** Option C, scheme `webmerc-parent-z3-v1`.

- Bins are content-addressed NDJSON. The release checksum is verified before indexing.
- Boundary features are copied into each intersecting cell. Each cell emits only its own tiles. Identical tile bytes deduplicate; conflicting bytes fail the build.
- Polar matrices stay one bin per matrix. They are not quadtree-partitioned in this ADR.
- `BUILD_VERSION` is `1.2`. Partitions from 1.1 are not replayed.
- Placement clips and may simplify. It never emits a centroid substitute. Rejection reasons include `fanout_exceeded`, `vertex_budget`, `invalid_geometry`, and `collapsed_to_point`.
- Multi-geometries are placed per part so one part near the antimeridian does not inflate the other part's bbox. Each emitted piece keeps the part's type (polygon, line, or point).

**Not accepted:** a canonical spatial partition key. ADR-0005 stays deferred.

## Rationale

The quadtree is already the tile address space, so the read unit and the write unit are the same math. A synthetic 20,000-feature collection (3.5 MB JSON) peaked at 22.3 MB when parsed as a document and 199 KB when streamed one feature at a time (about 112×), measured by `tracemalloc` on 2026-12-06. That is evidence about the parse, not a claim about the 90 MB pilot, which was not rebuilt in this session (no PostGIS).

## Consequences

- Positive: partition memory follows the cell (or one feature, for a coarse zoom), not the parsed release. Misleading point substitution is gone.
- Trade-offs: zooms 0–2 still read every bin, streamed. A feature copied into many cells can be counted once per partition. Polar builds are not spatially split. `build_tileset` (no production caller) still loads the whole collection, but it uses the same placement rules.
- Migration/compatibility: tile archives built at 1.2 will not byte-match 1.1, because capped features no longer become points and multi-part features may be emitted as separate pieces. The archive schema is unchanged.
- Security/licensing/operations: bins are derived artifacts of an already admitted release. They do not cross licence domains.

## Validation plan

- Unit tests: streaming parse, two-cell bins, antimeridian cell count, parent-cell ownership, k-way merge, rejection without a point (`tests/test_tile_spatial.py`, `tests/test_tile_geom.py`, `tests/test_tile_assemble.py`).
- Workflow test on PostGIS (`tests/test_tile_jobs_db.py`) — **NOT RUN** here: `MERIDIAN_PG_PASSWORD` is unset and Docker is not running.
- Pilot z0–7 rebuild with RSS, bytes read, and checksum — **NOT RUN**. Same reason. Required before calling M9-E done.

## Revisit conditions

- A measured pilot rebuild shows a cell still holds an unacceptable fraction of the release (dense countries at z3). Raise the index zoom or split again; do not switch to H3/S2 without the ADR-0005 prototype.
- Polar coverage becomes a real build. Give those matrices their own projected parent cells.
- ADR-0005 is decided. Revisit whether bins should be stored in that key. Do not migrate canonical tables as a side effect of this ADR.
