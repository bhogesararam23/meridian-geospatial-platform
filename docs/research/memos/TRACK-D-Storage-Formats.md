# Research Memo (raw) — Data Formats & Storage Architecture

**Source:** independent research subagent, 2026-12-02. Durable citation record for ADR-0006 and SYSTEM_ARCHITECTURE.md §8. [VERIFIED] = confirmed against official spec/docs; [INFERRED] = engineering judgment, not benchmarked.

## Six workloads

Immutable raw snapshots; versioned canonical entities (planet-scale points/lines/polygons); analytical processing; vector tile publishing; raster distribution; offline packages. Different access patterns → polyglot stack is unavoidable; question is which one.

## Technology findings

- **PostgreSQL+PostGIS:** geometry/geography types, GiST/BRIN/SP-GiST, ST_AsMVT, pg_tileserv-class serving; declarative partitioning (v11+) + pg_partman. [VERIFIED: postgis.net/docs/ST_AsMVT.html; postgresql.org/docs/current/ddl-partitioning.html; github.com/pgpartman/pgpartman] Planet-scale guidance [INFERRED]: spatial partitioning (S2/H3 cell or lat/lon grid) essential — single global GiST becomes write bottleneck; BRIN only for cluster-ordered inserts; TOAST out-lines wide geometries >~2KB; versioning needs append-only versions + current pointer or temporal tables; 64–256GB RAM + NVMe typical.
- **GeoParquet/Parquet:** Parquet 2.11 (2025-03) added native GEOMETRY/GEOGRAPHY logical types + per-row-group geospatial stats; GeoParquet 2.0.0 re-centers on them; `geo` JSON metadata retained for CRS/winding/primary_column; **GeoParquet 2.0 released but pending formal OGC approval**. Columnar = 10–100× compression/scan vs row stores; row-group bbox stats enable spatial predicate pushdown. [VERIFIED: geoparquet.org/releases/ ; geoparquet.org/releases/v2.0.0/ ; github.com/opengeospatial/geoparquet] WKB-in-Binary (1.x style) remains pragmatic interop today [INFERRED].
- **GeoPackage:** OGC 12-128r19 v1.4.0 (approved 2023-12-05). Right for offline packages; SQLite single-writer, poor concurrent serving/planet-scale scans; embed PMTiles/COG for heavy content. [VERIFIED: ogc.org/standards/geopackage ; docs.ogc.org/is/12-128r19]
- **COG:** TIFF profile, internal tiling (~512px), overviews, header-first layout for HTTP range requests; immutable-friendly; overviews ~double storage — choose levels deliberately. [VERIFIED: gdal.org/drivers/raster/cog.html]
- **PMTiles v3:** single-file z/x/y archive, HTTP range requests, gzip/brotli/zstd, read-only, CDN-cacheable, zero-maintenance; MBTiles effectively superseded for new work [INFERRED]. Dynamic serving (ST_AsMVT/Martin) required for mutable data — **tiles are release artifacts either way**. [VERIFIED: github.com/protomaps/PMTiles spec v3; docs.protomaps.com/pmtiles]
- **MVT spec:** protobuf tiles, stable open spec — de facto web vector interchange. [VERIFIED: github.com/mapbox/vector-tile-spec]
- **Apache Iceberg:** spec v1/v2/v3 adopted, v4 in dev; v3 adds native geometry/geography types, row lineage, variant; latest release 1.12.0 (2026-09-29). Table format on object storage: snapshot isolation/versioning, schema evolution, hidden partitioning, ACID-ish commits. NOT a database — no low-latency point queries; spatial predicates rely on Parquet stats + partition pruning; writes via catalog-aware engines; v3 geometry engine support still rolling out [INFERRED risk]. [VERIFIED: iceberg.apache.org/spec ; iceberg.apache.org/releases]
- **Object storage:** S3-compatible content-addressed immutable snapshots + Object Lock/WORM — required by licensing rules regardless of canonical choice. [VERIFIED practice; AWS S3 Object Lock docs]
- **Alternatives:** DuckDB+spatial (ETL/local analytics, not server DB); ClickHouse (columnar OLAP, geopoint types — analytics engine candidate); HBase/Bigtable-style (point lookups scale but weak polygon/analytics semantics); Elasticsearch/OpenSearch (geo_shape/geo_point good for derived search index — not canonical storage).

## Architecture comparison

**A — Postgres-canonical + object archive + derived products:** one heavyweight stateful DB owns truth; everything else stateless/rebuildable. Best interactive spatial queries; analytics weak → mandatory Parquet export; single-writer primary; lowest adoption cost, highest cost if outgrown.

**B — Lakehouse-first (Iceberg canonical on S3) + serving DBs + batch tiles:** native snapshot versioning, best analytics/horizontal scale; weak interactive queries without serving tier; higher upfront complexity (catalog + engines + Iceberg-native ETL); repartitioning large tables costly — partition design (S2/H3) must be early.

**Convergent observation:** both architectures produce identical artifact layers (archives, GeoParquet/Iceberg, PMTiles, COGs, GeoPackage). They differ only in where mutable queryable truth lives. Hybrid possible but "which is canonical" becomes an ADR question.

## Cross-cutting recommendations (inputs to ADR-0006)

1. Archive layer settled: S3-compatible content-addressed immutable snapshots + manifests/checksums.
2. Tiles are release artifacts: PMTiles/CDN static; dynamic serving only for near-real-time.
3. Offline: GeoPackage 1.4.0 vector+metadata; embed PMTiles/COG for heavy content.
4. Analytics: GeoParquet interchange either way; Iceberg optional versioning/catalog.
5. GeoParquet 2.0 caution: pin engine versions, keep WKB fallback reader.
6. Iceberg v3 geometry types new — verify engine support before relying on native geometry columns.
7. Spatial partitioning is the most consequential early decision in either architecture.
8. Search is derived: ES/OpenSearch index of released entities, not canonical storage.

## Sources

geoparquet.org/releases/ + /v2.0.0/ + github.com/opengeospatial/geoparquet; github.com/protomaps/PMTiles spec v3 + docs.protomaps.com/pmtiles; ogc.org/standards/geopackage + docs.ogc.org/is/12-128r19; iceberg.apache.org/spec + /releases; postgresql.org/docs/current/ddl-partitioning.html; github.com/pgpartman/pgpartman; postgis.net/docs/ST_AsMVT.html; gdal.org/drivers/raster/cog.html; github.com/mapbox/vector-tile-spec; docs.aws.amazon.com S3 Object Lock.
