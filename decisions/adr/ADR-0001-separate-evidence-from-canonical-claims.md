# ADR-0001 — Separate source records, assertions, observations, and canonical representations

- **Status:** accepted
- **Scope:** the *decision* to separate evidence from canonical claims is accepted per agreed project direction in PROJECT_STATUS.md / master report §7; the field-level schema details in the companion document remain proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001); acceptance derives from the agreed strategy recorded in PROJECT_STATUS.md, not from this task's own assertion
- **Related tasks:** GEO-0001; implements agreed strategy in PROJECT_STATUS.md and master report §7

## Context

Geographic platforms repeatedly fail by conflating "what a source said" with "what is true", and "the thing" with "one depiction of the thing". Meridian must ingest dozens of heterogeneous sources describing the same world, preserve disagreements, and remain auditable for decades.

## Requirements and constraints

- Attribute-level provenance and reproducibility are foundational (AGENTS.md §5, master report §7).
- Conflicting source claims must be preservable, not silently merged.
- Canonical data must be rebuildable from sources + recorded transformations.
- Agents must propose; deterministic policy must dispose.

## Options considered

### Option A — Single canonical table per feature class, sources as provenance columns
Advantages: simple queries; low storage. Disadvantages: loses per-source claims, cannot represent disputes, cannot rebuild, merges evidence irreversibly.

### Option B — Full separation: SourceRecord / Assertion / Observation / Representation / Entity / Relationship / ChangeEvent (chosen)
Advantages: complete provenance, dispute preservation, replay/rebuild, licence lineage per record, auditability. Disadvantages: more tables, more complex queries, larger storage.

### Option C — Entity-attribute-value with per-attribute source tags only
Middle ground; retains per-attribute provenance but collapses assertions and observations into tags, losing evidence-event semantics (method, observer, artifacts) and making dispute/replay semantics ad hoc. Rejected as primary model; its simplicity is achievable via views over Option B.

## Decision

Adopt Option B as defined in `docs/architecture/CANONICAL_GEOGRAPHIC_DATA_MODEL.md` §3. The model defines **ten** distinct record concepts (Entity, Representation, GeometryVersion, SourceRecord, Assertion, Observation, Relationship, ChangeEvent, QualityAssessment, PublicationManifest); all are mandatory, with GeometryVersion acting as the versioned geometry component of a representation.

## Rationale

It is consistent with how mature systems separate evidence from belief — OSM's node/way/tag + history model, GeoNames' feature codes + alternate names, and bitemporal database literature (Snodgrass) — and it is the only option satisfying all constraints simultaneously. Cost is complexity, managed through views and published projections rather than schema compromise.

## Consequences
- Positive: full auditability, dispute preservation, reproducible releases, licence-domain enforcement per record.
- Trade-offs: query complexity (mitigated by canonical "current view" projections); storage overhead (mitigated by partitioning and Parquet archival of history).
- Migration/compatibility: n/a — greenfield.
- Security/licensing/operations: licence lineage becomes a first-class column path; OSM domain isolation implementable.

## Validation plan

- Schema review against all six feature-class lifecycle cases.
- Prototype: ingest two conflicting sources for one region; demonstrate preserved dispute + reproducible rebuild.

## Revisit conditions

- If profiling shows assertion volume makes canonical queries untenable after materialized-view optimization.
- If a standards body publishes a canonical geographic model Meridian should align with.
