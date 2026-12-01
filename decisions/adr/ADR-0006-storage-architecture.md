# ADR-0006 — Canonical storage architecture: Postgres+PostGIS operational store with columnar/object-store analytics

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; research basis: `docs/research/memos/TRACK-D-Storage-Formats.md`

## Context

Meridian has six distinct storage workloads: immutable raw archives, versioned canonical entities, analytical processing, vector tile publishing, raster distribution, offline packages. No single system optimally serves all six. The decision is where *mutable, queryable truth* lives.

## Requirements and constraints

- ACID canonical writes via proposal pipeline; bitemporal queries; spatial indexing; sub-second interactive lookups for engines; columnar analytics without scanning the OLTP store; immutable reproducible releases; manageable ops for a small team; self-hostable.

## Options considered

### Option A — PostgreSQL+PostGIS canonical + S3 immutable archive + GeoParquet/Iceberg analytics + PMTiles/MVT tiles + COG rasters + GeoPackage offline
One heavyweight stateful system owns truth; everything else is stateless or rebuildable. PostGIS gives geometry/geography, GiST/SP-GiST, ST_AsMVT, partitioning, mature tooling. Iceberg optional later for lakehouse analytics.

### Option B — Lakehouse-first: Apache Iceberg canonical tables on object storage + serving databases (PostGIS/ClickHouse) materialized from Iceberg + batch tile pipelines
Excellent analytics and native snapshot versioning; but point/interactive queries are weak without a serving tier anyway; higher distributed-systems complexity upfront (catalog, engines, Iceberg-native ETL); engine support for new Iceberg v3 native geometry types still rolling out.

### Option C — Document/wide-column store (e.g., MongoDB, Cassandra, Bigtable-style)
Scales point lookups but lacks mature polygon semantics, geodesy, and analytical tooling — rejected for canonical geodata.

## Decision

Proposed: **Option A** — Postgres+PostGIS as the operational canonical store; S3-compatible content-addressed object storage for immutable source archives; GeoParquet as the analytical interchange (Iceberg catalog optional, deferred until analytics scale demands it); MVT tiles materialized from releases (PMTiles for static distribution, dynamic ST_AsMVT-class serving for near-real-time); COG for rasters; GeoPackage for offline bundles.

## Rationale

Fastest path to a working M1–M3 pipeline with the richest geospatial semantics; lowest "moving parts that matter"; every downstream artifact is identical under either architecture, so the reversible decision is deferred to where truth lives — and Postgres is the reversible choice *now* because Iceberg remains available later as an analytics export without changing canonical truth. Option B's advantages (snapshot versioning) are largely replicated by Meridian's own release/manifest versioning.

## Consequences
- Positive: mature ecosystem (PostGIS/GEOS/PROJ/GDAL), sub-second spatial queries, simplest ops story, easiest hiring/debugging.
- Trade-offs: analytical scans are the weak point → mandatory Parquet export path; single-writer primary; versioning is application-level (mitigated by ADR-0001/0003 design); canonical migration at planet scale would be expensive if Option B ever wins — revisit criteria below guard this.
- Migration/compatibility: canonical schema is the expensive artifact; keep storage access behind repository interfaces.
- Security/licensing/operations: one stateful DB to secure/backup (PITR, replicas); object storage needs WORM/Object-Lock for archive immutability.

## Validation plan

- Prototype: partitioned PostGIS schema (per ADR-0005) at synthetic planet-scale volume; measure ingestion write rate, current-view query latency, tile-generation scan time.
- Verify GeoParquet export round-trip fidelity (geometry + attributes + domain tags) for a sample release.
- Estimate storage growth: entities × versions × bitemporal ranges.

## Revisit conditions

- Measured evidence that Postgres cannot meet interactive or ingest SLOs at target scale.
- Analytics workloads dominate such that lakehouse-first becomes clearly superior — migration cost then justified by evidence, not fashion.
- Postgres/PostGIS licence or maintenance trajectory changes adversely (both permissive/healthy today).
