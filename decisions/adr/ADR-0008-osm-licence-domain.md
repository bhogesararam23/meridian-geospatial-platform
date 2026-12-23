# ADR-0008 — OSM-derived data isolation and licence-domain architecture

- **Status:** proposed
- **Scope:** policy direction agreed; legal questions gate implementation details
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; legal review register L1–L4 in DATA_AND_LICENSING_POLICY.md §11

## Context

OSM data is ODbL-licensed. A canonical database that merges OSM content with independent data may constitute an ODbL "Derivative Database", triggering share-alike and machine-readable-alterations obligations on public distribution. Storage separation alone does not resolve derivative/collective-database questions. Meridian's hybrid data strategy requires a defensible boundary.

## Requirements and constraints

- OSM attribution and ODbL obligations preserved end-to-end.
- No OSM content silently contaminating incompatible publication products.
- Cross-domain entity resolution still possible (OSM road ↔ official road) without licence leakage.
- Architecture must not pre-judge the legal question — it must keep options open pending counsel.

## Options considered

### Option A — Hard domain isolation: separate OSM ingestion pipeline, OSM-derived records tagged `domain:osm` end-to-end, cross-domain links by ID/relationship only (no attribute copying), publication filter per domain
Cleanest enforceable boundary; preserves the Collective-Database argument (independent databases referenced, not merged); costs some reconciliation richness.

### Option B — Fully merged canonical store with per-record licence tags
Maximum reconciliation simplicity; but if counsel rules the merged DB is a Derivative Database, ALL contained data may be tainted — highest risk.

### Option C — No OSM ingestion at all
Avoids ODbL entirely; sacrifices the best global road/building/landuse source and contradicts the hybrid strategy — rejected.

## Decision

Proposed: Option A. Implement licence domains (`domain:open`, `domain:sharealike`, `domain:osm`, `domain:restricted`, `domain:original`) as lineage tags enforced at manifest assembly; OSM records flow through a dedicated pipeline stage; cross-domain matching produces ID-level relationships (`possibly_same_as`, `same_as`) and does not copy OSM attribute values into other domains unless counsel approves. Publication manifests record every record's domain and resolve obligations per product.

## Rationale

Option A is the only approach that is defensible under *both* likely legal outcomes (Derivative vs Collective). It also happens to be the design AGENTS.md §5 already mandates. The cost — constrained cross-domain enrichment — is acceptable because matching itself (IDs, scores, geometry overlap) does not require copying content.

## Consequences
- Positive: enforceable licence boundary; preserves legal optionality; clean attribution generation; auditability of OSM contribution per published feature.
- Trade-offs: some enrichment workflows must be domain-aware; a "unified view" product may need runtime domain-aware assembly rather than a single merged table.
- Migration/compatibility: domain tags must exist from first schema — retrofitting lineage is nearly impossible.
- Security/licensing/operations: **blocking legal review L1–L4 required before M2 production publication**; until then OSM domain is ingest-only for internal evaluation.

## Validation plan

- Fixture: ingest OSM extract + independent source for same region; demonstrate (a) cross-domain match links exist, (b) no OSM attribute values appear in `domain:open` records, (c) manifest domain filtering excludes/includes correctly, (d) OSM attribution strings generate correctly.
- Legal opinion obtained and recorded before any public OSM-derived product.

## Revisit conditions

- Counsel determines a different structure is required (e.g., Collective Database needs physical separation at storage level, not just logical tags) → adjust isolation mechanism, keep policy.
- ODbL revision or OSMF policy change.
- Overture/other permissive sources reduce dependence on direct OSM ingestion.
