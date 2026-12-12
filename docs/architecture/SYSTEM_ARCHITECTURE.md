# System Architecture Overview

**Status:** Proposed baseline (GEO-0001). Subsystem boundaries are stable enough to guide M1–M3 work; technology bindings remain `proposed` in ADRs.
**Companion docs:** `CANONICAL_GEOGRAPHIC_DATA_MODEL.md`, `GLOBAL_GEOMETRY_AND_CRS.md`, `../data/DATA_AND_LICENSING_POLICY.md`, `../agent-protocol/AUTONOMOUS_DATA_OPERATIONS.md`, `../quality/QUALITY_AND_TESTING.md`, `../research/COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md`.
**Evolution (PROPOSED):** [LANGUAGE_STRATEGY.md](LANGUAGE_STRATEGY.md), [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md), [COMPONENT_BOUNDARIES.md](COMPONENT_BOUNDARIES.md), [DATA_AND_COMPUTE_FLOWS.md](DATA_AND_COMPUTE_FLOWS.md), [../roadmap/TECHNOLOGY_EVOLUTION.md](../roadmap/TECHNOLOGY_EVOLUTION.md). CURRENT implementation record: `docs/current/ARCHITECTURE.md`.

## 1. Architectural objective

Separate source acquisition, rights/provenance, canonical geographic data, processing engines, and public products. Components communicate through versioned contracts and published datasets rather than reaching into each other's internal storage. The ingestion system does not own canonical truth; the renderer does not own geographic facts; the routing engine does not rewrite the road database. Engines consume pinned, versioned geographic releases.

## 2. Planes

1. **Source ecosystem:** government, national mapping agencies, independent GIS, research, community, remote sensing, and eligible open datasets.
2. **Autonomous operations:** discovery, source profiling, rights assessment, acquisition, extraction, schema mapping, normalization, identity resolution, reconciliation, enrichment, verification, quality evaluation, publication.
3. **Geographic foundation:** source registry, immutable source archive, source records, entities, geometry versions, assertions, observations, relationships, change events, quality assessments, rights/lineage, publication manifests.
4. **Geospatial engines:** rendering, tiles, spatial querying, coordinate transformations, topology, geocoding, search, routing, map matching, navigation, analysis, raster processing, distribution.
5. **Public products:** web/mobile/desktop maps, developer APIs, SDKs, downloads, hosted and self-hosted deployments.

## 3. Subsystem catalogue

Each subsystem lists: responsibility, owns, must-not-own, primary interfaces.

### 3.1 Source Registry

- **Owns:** source identity, publisher/creator metadata, rights classification, coverage, update schedule, licence evidence snapshots, admission status, dataset cards.
- **Must not own:** canonical geographic truth; any mutable dataset content.
- **Interfaces:** dataset card schema (`docs/templates/DATASET_CARD_TEMPLATE.md`), machine-readable manifests under `source-manifests/`, registry API (proposed).

### 3.2 Acquisition

- **Owns:** retrieval of source files/APIs, immutable snapshot storage (content-addressed object storage), checksums, fetch provenance.
- **Must not own:** parsing, rights adjudication, source modification.
- **Interfaces:** snapshot manifest (URI, SHA-256, bytes, fetched_at, fetcher identity); write-once semantics.

### 3.3 Extraction

- **Owns:** format-specific parsers (SHP/GPKG/GeoJSON/GeoParquet/CSV/raster formats), staging records, extraction adapter versions.
- **Must not own:** canonical writes; schema invention (maps to canonical candidates only).
- **Interfaces:** staging record schema; adapter version registry; quarantine output for unparseable input.

### 3.4 Normalization

- **Owns:** source-schema → canonical-candidate mapping, CRS normalization metadata, attribute dictionary mapping.
- **Must not own:** rights adjudication; entity merge decisions.
- **Interfaces:** assertion-candidate records; mapping-table versions.

### 3.5 Identity Resolution

- **Owns:** blocking, match scoring, `possibly_same_as`/`same_as` proposals, external-ID mappings.
- **Must not own:** unlogged merges; canonical writes.
- **Interfaces:** match proposals with per-signal scores and evidence; entity external-ID index.

### 3.6 Canonical Store

- **Owns:** versioned entities, representations, geometry versions, assertions, observations, relationships, change events, quality assessments, publication manifests.
- **Must not own:** raw archives (immutable object storage); derived indexes (rebuildable).
- **Interfaces:** proposal intake only — no direct agent writes; read APIs for engines; bitemporal query contract.
- **Candidate implementation:** PostgreSQL + PostGIS (ADR-0006, proposed).

### 3.7 Quality

- **Owns:** deterministic validators (schema, CRS, geometry validity, topology, licence-domain), quality assessments, golden fixtures, benchmark harnesses.
- **Must not own:** unexplained mutation; threshold weakening to pass.
- **Interfaces:** validation reports; quality score records; release gates.

### 3.8 Publication

- **Owns:** release assembly, licence-domain filtering, attribution generation, manifests, checksums, rollback pointers.
- **Must not own:** source discovery; canonical mutation.
- **Interfaces:** published artifacts (GeoParquet datasets, PMTiles/MVT tiles, COGs, GeoPackage bundles) + manifest; pin = immutable release ID.

### 3.9 Engines (plane 4)

| Engine | Owns | Consumes | Must not own |
|---|---|---|---|
| Tile engine | Tile generation, PMTiles/MVT encoding, tile manifests | Pinned releases | Canonical store writes |
| Renderer | Map presentation, style evaluation | Tile/style specs | Geographic fact authority |
| Geocoder/search | Address/place indexing, candidate generation, ranking | Published gazetteer + POI releases | Source-of-record editing |
| Routing | Road graph, pathfinding, map matching, isochrones | Versioned road network releases | Road-fact authority |
| Analysis/raster | Spatial analysis, raster processing | Published datasets + COGs | Canonical mutation |

## 4. Data flows

### 4.1 Ingestion (source → canonical)

```
source URL ──▶ registry admission (rights check)
     │
     ▼
acquisition ──▶ immutable snapshot (SHA-256) ──▶ archive
     │
     ▼
extraction ──▶ staging records (adapter versioned)
     │
     ▼
normalization ──▶ assertion candidates
     │
     ▼
identity scoring ──▶ proposals ──▶ verification ──▶ policy
     │                                            │
     │              ┌─────────────────────────────┤
     ▼              ▼                             ▼
  accept        reject/retry                  quarantine
     │
     ▼
canonical version + ChangeEvent ──▶ quality gates ──▶ release manifest
```

### 4.2 Publication (canonical → product)

```
pinned release ──▶ domain/rights filter ──▶ attribution assembly
     │
     ├──▶ GeoParquet/Iceberg datasets (analytics/distribution)
     ├──▶ MVT tiles → PMTiles archives (static) / dynamic serving (near-real-time)
     ├──▶ COG rasters (raster distribution)
     ├──▶ GeoPackage bundles (offline)
     └──▶ search/route/geocode derived indexes (rebuildable)
```

Every artifact carries its manifest slice: sources, licences, versions, quality summary.

### 4.3 Serving

Public products read **only** published releases and derived indexes — never canonical staging, never quarantined data, never unmanifested records. Self-hosted deployments consume the same artifacts.

## 5. Trust boundaries

| Boundary | Rule |
|---|---|
| External → acquisition | All downloads untrusted; sandboxed parsing; no script execution; checksum pinning |
| Agents → canonical | Proposals only; no direct writes; every mutation via ChangeEvent |
| Domains → publication | Licence-domain matrix enforced at manifest assembly; quarantined never publishes |
| Canonical → engines | Engines consume pinned releases; cannot mutate canonical |
| Development agents → repo | Direct commits to `main` by default (permanent policy); task branches only for owner-requested isolation, milestone PRs, or concurrent agents; PR gates for milestone merges | |

## 6. Failure handling

- Snapshot corruption → checksum mismatch → re-fetch or quarantine source.
- Parser failure → stage output quarantined with adapter version + input checksum for replay.
- Model failure → retry with backoff / alternate permitted model → quarantine (AUTONOMOUS_DATA_OPERATIONS.md §6).
- Contradictory proposals → preserved; policy decides; never last-write-wins.
- Bad release → manifest-pinned rollback; prior release immutable.
- Index corruption → derived indexes are rebuildable from canonical; rebuild is a first-class operation.

## 7. Scaling considerations

- Canonical store: spatial partitioning (H3/S2 cells × release) is the key early decision — prototype before M2 schema freeze (GLOBAL_GEOMETRY_AND_CRS.md §8).
- Archive: object storage scales trivially; lifecycle tiers for cold snapshots.
- Tiles: PMTiles on CDN for static; dynamic serving only for near-real-time layers.
- Analytics: columnar exports (GeoParquet) for bulk; avoid scanning canonical OLTP for analytics.
- Agents: workflow-per-job; horizontal worker scaling; model serving is the likely bottleneck — batch where possible.

## 8. Technology candidates (not frozen)

| Layer | Candidate | Status |
|---|---|---|
| Operational store | PostgreSQL + PostGIS | Leading candidate — ADR-0006 (proposed) |
| Immutable archive | S3-compatible object storage, content-addressed | Effectively decided by policy; formal ADR |
| Analytics | GeoParquet (+ optional Iceberg catalog) | Proposed |
| Tiles | MVT spec; PMTiles distribution; dynamic via ST_AsMVT/Martin-class servers | Proposed |
| Raster | COG on object storage + tile server | Proposed |
| Offline | GeoPackage 1.4.0 (+ embedded PMTiles/COG) | Proposed |
| Orchestration | Temporal | Candidate; prototype at M3 |
| Inference | Self-hosted open-weight models | Required direction; model TBD |
| Core language | Rust | Candidate for services/pipeline |
| Renderer | C++/Rust prototype | M4 |

Full alternatives analysis: `../research/COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md`.

## 9. Open decisions (tracked as ADRs or research questions)

Machine-readable schema artefacts for registry manifests, staging records, proposals, and publication manifests are **M1 deliverables** — GEO-0001 fixes the conceptual contracts only; `schemas/` currently holds placeholders.

- Canonical store: Postgres-canonical vs lakehouse-first hybrid (ADR-0006).
- Spatial partitioning scheme: H3 vs S2 (ADR-0005).
- Workflow runtime: Temporal vs alternative (ADR-0007).
- Model runtime/serving stack (M3).
- Search index technology (Elasticsearch/OpenSearch vs alternatives) — M5.
- Routing engine choice: OSRM vs Valhalla vs GraphHopper vs own — M6; research memo informs.
- Renderer implementation — M4.
