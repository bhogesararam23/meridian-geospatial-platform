# Project Status

**Project:** Meridian — Global Geospatial Platform (working codename)  
**Stage:** M1–M7 implemented and closed (GEO-0009); M8 public provider delivered as self-hostable developer preview (GEO-0010).  
**Current milestone:** GEO-0010 complete pending final CI — unified public `/v1` gateway (streaming, body caps, scopes, Postgres rate limits, usage retention), TypeScript + Python SDKs, gateway-only web map with 17/17 Playwright E2E, Docker/Compose self-hosted deployment verified live, reviews G1–G3 dispositioned. GEO-0009 (M7) closed: raster cache implemented, hillshade fixes, browser E2E done; residuals are z8-only pilot archive coverage and line-label placement (documented).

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

1. Specify canonical entities, representations, assertions, observations, and relationships — drafted (GEO-0001, proposed).
2. Specify global geometry and CRS requirements — drafted (GEO-0001, proposed).
3. Define source registry, lineage, and licensing model — implemented (GEO-0002): JSON Schemas v1.0, fail-closed validator (`scripts/registry_check.py`), 14 evidence-backed dataset seeds, CI workflow.
4. Define OSM isolation and cross-domain controls — drafted (ADR-0008); **legal review L1–L12 required before M2 publication**.
5. Define agent task contracts, handoffs, and quality gates — extended (AUTONOMOUS_DATA_OPERATIONS.md, GEO-0001).
6. Research sources and rights for the first feature classes — 23 dataset records registered across 22 providers (10 accepted, 7 accepted_with_restrictions, 2 candidate, 2 quarantined, 2 rejected); coverage report at `docs/data/REGISTRY_COVERAGE.md`; still gaps in Middle East/Central Asia/islands — expand in GEO-0004+.
7. Record binding choices as ADRs — ADR-0001…0010 created (1 accepted, 1 deferred, 8 proposed).

## Not decided

Final public brand, code/data licences, exact production stack, ontology details, agent/model runtime, hosting topology, and first public release scope.

## Current work

**GEO-0001 — Complete the Architecture Foundation:** merged via PR #1 (merge commit `f2040f3` on `main`). All deliverables drafted; ten ADRs written; two adversarial review rounds performed and findings corrected; deterministic doc validation added (`scripts/check_docs.py` + GitHub Actions). See `tasks/active/GEO-0001/` for task packet, work log, and handoff.

**GEO-0002 — M1 Source Intelligence Foundation:** implemented on `main`. Source-intelligence model (`docs/data/SOURCE_INTELLIGENCE_MODEL.md`), dataset-card/provider JSON Schemas v1.0, registry validator + operator guide (`docs/data/SOURCE_REGISTRY.md`), 13 providers + 14 dataset records under `source-manifests/`, 24-test suite, `registry-quality` CI. See `tasks/active/GEO-0002/`.

**GEO-0003 — M1 Remainder (acquisition, archive, profiling, registry expansion):** implemented on `main`. JSON Schema enforcement in the validator; registry expanded to 22 providers / 23 datasets; acquisition engine with fail-closed policy gate, SSRF-hardened pinned-IP downloader, immutable content-addressed archive with tamper-evident ledger, magic-byte file profiler, CLI, 122 offline tests, benchmarks, two adversarial review rounds dispositioned. See `tasks/active/GEO-0003/` and `docs/architecture/ACQUISITION_ARCHIVE_PROFILING.md`.

**GEO-0004 — M2 Canonical Geographic Foundation:** implemented on `main` (dev-grade, not production). 18 versioned JSON Schemas; UUIDv7 IDs + `mer:entity/` public IDs; Postgres 16 + PostGIS 3.4 persistence with checksum-verified migrations; bitemporal assertions/representations/relationships with verified as-of queries; geometry contract (CRS84 lon/lat canonical, axis-order trap handled, invalid/unknown-CRS quarantined verbatim); immutable SourceRecord staging with idempotent re-extraction (geojson+csv adapters); proposal→verdict→policy pipeline as the only canonical write path (policy/1.1 after three adversarial reviews — licence-domain laundering closed, apply-failure `failed` status, provenance links on acceptance); licence-domain inheritance with OSM isolation; provenance graph; internal domain API; 206 tests green locally incl. real PostGIS; benchmarks in `benchmarks/RESULTS_M2.md`; CI PostGIS service workflow. See `tasks/active/GEO-0004/`, `docs/architecture/M2_CANONICAL_IMPLEMENTATION.md`, `CANONICAL_DATABASE.md`, `EXTRACTION_AND_PROPOSALS.md`, `INTERNAL_API.md`. **Not production-ready:** single-node dev DB, no PITR, no public API, OSM legal review outstanding, ADR-0005 partitioning still deferred.

**GEO-0005 — M3 Autonomous Data Operations, Identity Resolution and Reproducible Releases:** implemented on `main` (dev-grade). Postgres-backed durable workflow engine (ADR-0007: SKIP LOCKED queue over Temporal — same durability domain, zero new infra) with leases, heartbeats, bounded retries, stage audit and CLI; GeoPackage/GeoParquet/Shapefile adapters + versioned schema mapping; deterministic entity-resolution engine (5 signals, spatial blocking, persisted candidates, golden eval precision 0.70 / recall 0.875 / strong_false_positives 0); H3-vs-S2 blocking benchmark → ADR-0005 evidence; deterministic quality engine (6 rules → quality_assessments); reproducible release system (content-addressed artifacts, hard licence/provenance/quality gates, policy-controlled activate/rollback, rebuild-verified checksums); real Natural Earth pilot (258 records → 257 country entities, 1 correct quarantine); ops summaries + `workflow explain`/`status` CLI; 259 tests green on real PostGIS; three adversarial reviews dispositioned in `tasks/active/GEO-0005/REVIEWS.md`. Benchmarks in `benchmarks/RESULTS_M3.md`. **Not production-ready:** single-node dev DB, no distributed workers, release locators are local paths, antimeridian geometries stored verbatim (consumers must cut), no public API.

**GEO-0006 — M4 Global Tile Infrastructure, Release Distribution and Original Renderer Prototype:** implemented on `main` (dev-grade). Content-addressed portable object storage (local + S3/MinIO); Web Mercator + custom polar-stereographic tile matrices; release-pinned MVT generation (layer per entity_class, property allowlist, stable feature ids) and deterministic gzip PMTiles packaging; decomposed durable tile-build workflows (plan → per-(matrix,zoom) partition children → checksum-verified assemble → activate) with content-addressed part artifacts and idempotent replay; FastAPI tile serving (TileJSON with real vector_layers, HTTP Range/206, ETag-304, immutable caching) plus dynamic release-pinned PostGIS MVT; independent TypeScript/WebGL2 renderer prototype (custom MVT/PMTiles decoders, Meridian Style Spec v1 with expressions, earcut triangulation, hand-authored glyphs — no MapLibre in the render path, ADR-0011); Natural Earth pilot rebuilt end-to-end (257 entities → 988 tiles z0–5, browser-verified via readPixels); three adversarial reviews dispositioned in `tasks/active/GEO-0006/REVIEWS.md`; renderer CI workflow added. Benchmarks in `benchmarks/RESULTS_M4.md`. **Not production-ready:** capped large features counted but untiled, dynamic endpoint lacks property-filter parity, polar seam clips rather than duplicates, admin-0-only coverage, dev-grade infra unchanged.

**GEO-0007 — M5 Global Gazetteer, Multilingual Search, Forward/Reverse Geocoding:** implemented on `main` (dev-grade). Postgres-native search backend (ADR-0012: pg_trgm + tsvector + PostGIS, no dedicated engine); migration 0009 (generation-pinned search documents/names/prefixes); deterministic multilingual normalization (norm/fold/roman, stdlib-only); indexed candidate retrieval + explainable ranking; forward/structured/reverse geocoding + autocomplete; `search_index` workflow (build→validate→activate→rollback, single-active invariant, build_complete gate); versioned FastAPI `/v1` API; GeoNames TSV/zip adapter (+alternateNamesV2 streaming, min_population, readme-decoy fix) and GNIS pipe-delimited adapter path (csv delimiter + zip member + skip_zero_coords); **real-data pilot complete**: 20 ingest workflows → 51,396 entities → release `rel-m5-pilot-01` → active index generation with 51,397 docs; golden eval 17/17 hit@1, MRR 1.000 (`benchmarks/RESULTS_M5.md`); renderer search UI; four adversarial review rounds dispositioned in `tasks/active/GEO-0007/REVIEWS.md`; 365 tests green on real PostGIS. **Not production-ready:** pilot corpus is bounded ~2.5–3.5k-record slices per country (major absent cities documented), alternateNamesV2 merge not yet run at scale, G-NaF/Overture deferred (documented), no street-address coverage, assertion-level licence projection into name rows is a known limitation, single-node dev infra unchanged.

**GEO-0008 — M6 Global Routing and Navigation Intelligence:** implemented on `main` (dev-grade); formal closeout completed under GEO-0009 workstreams A–D. Meridian-native routing engine (ADR-0013: in-process A*/Dijkstra, no hosted routing APIs); `routing_graph` build pipeline (TIGER/Line pilot: extract → topology → validate → activate, single-active generations, licence domains per edge); profiles car/bicycle/pedestrian with estimated road-class speeds honestly disclosed; route/matrix/nearest/isochrone/map-match services + FastAPI `/v1/routing/*`; turn restrictions + oneway tri-state (`unknown` routed both ways under disclosed exploratory assumption — TIGER carries no direction data); offline graph packages (`.mrgpkg.json.gz`, SHA-256 verified, DB-free route/matrix/isochrone/map-match); renderer route overlay + routing panel; **Delaware pilot verified on real data** — 167,746 nodes / 334,879 edges, 99.93% connected, Wilmington→Dover route + all services exercised. GEO-0009 correctness pass fixed same-edge-oneway detour bug, matrix/isochrone mid-edge snap accuracy (virtual snap positions), Viterbi/HMM map-match, DB-wipe guard. Three adversarial review passes dispositioned in `tasks/active/GEO-0008/REVIEWS.md`; handoff in `HANDOFF.md`; benchmarks in `benchmarks/RESULTS_M6.md`; 41 routing tests green on scratch `meridian_test`. **Not production-ready:** estimated speeds only, direction unknown pilot-wide, zero turn restrictions in pilot, single-node dev infra, no OSM road data (legal review outstanding), alternatives stub disclosed.

## Update rule

Only update this file for meaningful project-level changes. Task progress belongs in the task work log and its handoff; do not let every agent overwrite this shared file.
