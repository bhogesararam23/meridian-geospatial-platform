# Project Status

**Project:** Meridian — Global Geospatial Platform (working codename)  
**Stage:** Architecture and research; implementation has not started.  
**Current milestone:** M0 — architecture and data-foundation design.

## Agreed direction

- Global platform architecture; verified coverage expands progressively.
- Independent open-core mapping provider, not a TravelIntel subsystem.
- Hybrid public-data strategy: official, independent GIS, research, community, and eligible open sources.
- OSM-derived data stays in a separate lineage/licensing domain with controlled interoperability.
- Internal stable identifiers plus external source-ID mappings.
- Autonomous verification combines independent agents, evidence comparison, and deterministic checks.
- Model all major geographic domains; phase implementation and coverage.
- No routine human record-by-record approval. Unresolved rights or facts are quarantined.
- Self-hosted AI inference is the production target; no dependency on proprietary hosted-AI, mapping, routing, or geocoding APIs.
- Progressively develop our own renderer, tile, geocoding, search, routing, navigation, and distribution engines.
- Provenance, licensing, uncertainty, versioning, and reproducibility are foundational.

## Current technical candidates — not frozen

- PostgreSQL + PostGIS: operational geographic store.
- Immutable object storage: raw source snapshots.
- Parquet / GeoParquet: analytics and bulk distribution.
- COG: raster distribution.
- GeoPackage: portable/offline data.
- MVT and PMTiles: tile interchange/distribution candidates.
- Rust: core data and service implementation candidate.
- C++/Rust: renderer prototype candidates.
- Temporal: durable workflow orchestration candidate.

## Immediate priorities

1. Specify canonical entities, representations, assertions, observations, and relationships.
2. Specify global geometry and CRS requirements.
3. Define source registry, lineage, and licensing model.
4. Define OSM isolation and cross-domain controls; obtain legal review for publication boundaries.
5. Define agent task contracts, handoffs, and quality gates.
6. Research sources and rights for the first feature classes.
7. Record binding choices as ADRs.

## Not decided

Final public brand, code/data licences, exact production stack, ontology details, agent/model runtime, hosting topology, and first public release scope.

## Current work

No implementation task is active. Create a task packet before assigning work.

## Update rule

Only update this file for meaningful project-level changes. Task progress belongs in the task work log and its handoff; do not let every agent overwrite this shared file.
