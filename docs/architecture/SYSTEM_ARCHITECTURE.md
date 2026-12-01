# System Architecture Overview

## Architectural objective

Separate source acquisition, rights/provenance, canonical geographic data, processing engines, and public products. Components communicate through versioned contracts and published datasets rather than reaching into each other's internal storage.

## Planes

1. **Source ecosystem:** government, national mapping agencies, independent GIS, research, community, remote sensing, and eligible open datasets.
2. **Autonomous operations:** discovery, source profiling, rights assessment, acquisition, extraction, schema mapping, normalization, identity resolution, reconciliation, enrichment, verification, quality evaluation, publication.
3. **Geographic foundation:** source registry, immutable source archive, source records, entities, geometry versions, assertions, observations, relationships, change events, quality assessments, rights/lineage, publication manifests.
4. **Geospatial engines:** rendering, tiles, spatial querying, coordinate transformations, topology, geocoding, search, routing, map matching, navigation, analysis, raster processing, distribution.
5. **Public products:** web/mobile/desktop maps, developer APIs, SDKs, downloads, hosted and self-hosted deployments.

## Boundaries

| Subsystem | Owns | Must not own |
|---|---|---|
| Source registry | Source identity, rights, coverage, update metadata | Canonical geographic truth |
| Acquisition | Retrieval, checksums, immutable snapshots | Source editing |
| Extraction | Format-specific parsing into staging records | Canonical write authority |
| Normalization | Source-to-canonical mappings | Rights adjudication |
| Identity | Matching, external IDs, identity relationships | Unlogged merges |
| Canonical store | Versioned entities, geometry, attributes | Raw archive |
| Quality | Structural/spatial/semantic/temporal validation | Unexplained mutation |
| Publication | Reproducible releases and manifests | Source discovery |
| Renderer | Map presentation | Geographic fact authority |
| Tile engine | Tile generation and distribution | Canonical store |
| Geocoder/search | Address/place indexing and ranking | Source-of-record editor |
| Routing | Graphs, pathfinding, map matching | Road-fact authority |

## Core geographic concepts

Entity, representation, source record, assertion, observation, relationship, change event, quality assessment, and publication manifest must be separate concepts.

Internal IDs should be opaque; UUIDv7 is a candidate. Retain external IDs. A match is not automatically a merge. Record identity decisions and evidence.

Evaluate bitemporal modelling: valid time (when true in the world) and transaction time (when stored by the platform).

## OSM and rights domains

Maintain a separately controlled OSM-derived domain and independently sourced/original domains. Cross-reference where useful, but do not assume separate tables solve database-rights obligations. Cross-domain transformations and publication require documented rights analysis.

## Storage candidates

- Operational: PostgreSQL + PostGIS.
- Immutable raw archive: versioned object storage.
- Analytical: Parquet/GeoParquet.
- Raster: Cloud Optimized GeoTIFF.
- Portable/offline: GeoPackage.
- Vector tiles: MVT-compatible output; evaluate PMTiles for static distribution.

These are complementary layers, not competing canonical stores.

## Global geometry requirements

Design explicitly for CRS, datum and axis order, precision and uncertainty, antimeridian, polar regions, topology, invalid geometry, elevation, 2D/3D, raster/vector alignment, and geometry generalization. Web Mercator is not the universal authoritative CRS.

## Autonomous workflow

Agents produce structured evidence-bearing proposals. Raw archives are immutable. Canonical changes pass rights checks, deterministic tests, independent evidence checks, and publication policy. Outcomes: accept, reject, retry, quarantine.

## Open decisions

Canonical schema, assertion granularity, cross-domain legal boundaries, bitemporal implementation, global partitioning, model/workflow runtime, renderer backend, and raster/vector lifecycle.
