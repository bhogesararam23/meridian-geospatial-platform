# GEO-0004 — M2: Canonical Geographic Foundation

**Status:** in_progress
**Priority:** critical
**Integration owner:** Devin (SWE-2 Flash Medium)
**Assigned agent/role:** Devin, implementation agent
**Branch:** `main` (permanent direct-main policy)
**Related ADRs:** ADR-0001…0006 (canonical model, identifiers, bitemporal, geometry/CRS, spatial partitioning deferred, storage)
**Dependencies:** GEO-0001 (architecture), GEO-0002 (registry), GEO-0003 (acquisition/archive/profiler)

## Objective

Turn the conceptual canonical geographic data model into an operational foundation: versioned domain contracts, stable identifiers, bitemporal history, geometry/CRS-correct storage, Postgres+PostGIS persistence, source-record extraction staging, proposal/policy pipeline, provenance and licence-domain inheritance, internal domain API, concurrency/idempotency, tests, benchmarks, observability, docs, and three adversarial review passes.

## Scope

- Canonical JSON Schemas (Draft 2020-12) for all core objects.
- Identifier implementation (UUIDv7 + `mer:entity/` public IDs + external-ID mappings).
- Bitemporal assertions/representations/relationships with as-of queries.
- Geometry contract: lon/lat-first CRS84 canonical, axis-order rules, validity, derivation lineage (shapely for validation).
- Postgres+PostGIS schema + versioned migrations + migration runner (Docker Compose dev env, pinned postgis/postgis:16-3.4).
- Staging extraction: GeoJSON + CSV adapters → immutable SourceRecords (idempotent per snapshot+adapter).
- Proposal pipeline: proposal → deterministic validation → independent verdict → policy decision → ChangeEvent; idempotency keys.
- Provenance graph + licence-domain inheritance (OSM isolation preserved).
- Internal domain API (typed, versioned; core logic transport-independent).
- Concurrency/idempotency/transaction tests; geographic edge-case fixtures; benchmarks; observability hooks; docs; 3 adversarial reviews.

## Out of scope

Public APIs, map rendering, tiles, geocoding, routing, production ingestion, OSM legal resolution, H3/S2 freeze (ADR-0005 stays deferred).

## Acceptance criteria

See directive §22 — all items required; DB tests must run or be explicitly NOT RUN with reason.

## Work log

See `WORKLOG.md`. Handoff: `HANDOFF.md`.
