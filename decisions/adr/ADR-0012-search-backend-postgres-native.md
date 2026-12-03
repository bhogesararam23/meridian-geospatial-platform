# ADR-0012 — Search backend: Postgres-native (pg_trgm + tsvector + PostGIS), no dedicated search engine

- **Status:** accepted
- **Date:** 2026-12-03
- **Decision owner:** Meridian architecture (GEO-0007 / M5)
- **Related tasks:** GEO-0007 Workstreams B, D, G, K; ADR-0006 (storage), ADR-0007 (autonomous operations)

## Context

GEO-0007 requires a multilingual gazetteer with explainable ranking,
forward/reverse geocoding, and autocomplete over canonical releases.
The candidate backends were:

- **A. Dedicated engine** — Elasticsearch/OpenSearch, Meilisearch,
  Typesense, or PostgreSQL extension `pg_search`-style SQL surfaces.
- **B. Postgres-native** — `pg_trgm` similarity, `tsvector`/`tsquery`,
  PostGIS spatial predicates, plus Meridian-owned normalization,
  prefix index, and ranking code.

Constraints that decided it:

1. **Release-pinned consistency.** Search documents are *derived*
   artifacts of an immutable canonical release. A separate engine
   introduces a second consistency domain (index sync, version skew,
   partial-failure modes) that must be re-solved anyway.
2. **Licence/provenance audit.** Every document must trace to source
   records and licence domains. Keeping docs in Postgres lets the
   audit queries join `search_document_sources` → `source_records` →
   datasets in one transaction.
3. **Operational surface.** The platform already runs Postgres+PostGIS;
   a new stateful service (ES cluster) conflicts with the
   self-hostable, minimal-footprint posture (ADR-0007).
4. **Scale honesty.** Pilot scope is ~50k documents; even a full
   GeoNames ingest (~12M) is within pg_trgm/tsvector capability for
   interactive query latencies when generation-scoped and indexed —
   measured in `benchmarks/RESULTS_M5.md`. If measured latency ever
   demands it, the document schema is engine-agnostic enough to
   re-emit into a dedicated engine later (documents.py is the single
   builder).

## Decision

Postgres-native retrieval:

- `search_names.norm`/`fold` trigram GIN indexes for fuzzy matching.
- Generated `tsv` column (`to_tsvector('simple', norm)`) + GIN for
  token matching.
- `search_name_prefixes` bounded prefix table for autocomplete.
- PostGIS `ST_Contains`/`ST_DWithin`/`ST_DistanceSphere` for reverse
  geocoding — great-circle distances, never Web-Mercator planar.
- Ranking is Meridian code (`meridian/search/rank.py`) over retrieved
  candidates — every score component is inspectable (`explain`).

## Consequences

- No new infrastructure; migrations stay in `db/migrations/`.
- Fuzzy recall is bounded by `pg_trgm` similarity threshold —
  acceptable for toponym matching; documented limitation.
- `simple` text search config is deliberate: it does not stem, which
  is correct for proper nouns in arbitrary languages.
- Re-evaluation trigger: p95 query latency > budget at target corpus
  size, or need for BM25-style field weighting beyond hand-rolled
  scoring.
