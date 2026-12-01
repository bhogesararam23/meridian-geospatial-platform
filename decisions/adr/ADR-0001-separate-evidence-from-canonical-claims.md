# ADR-0001 — Separate source records, assertions, observations, and canonical representations

- **Status:** accepted
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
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
Middle ground; still loses observation-level evidence and assertion semantics; cannot cleanly represent inferred claims.

## Decision

Adopt Option B as defined in `docs/architecture/CANONICAL_GEOGRAPHIC_DATA_MODEL.md` §3. The nine core concepts are distinct and mandatory.

## Rationale

It is the only option satisfying all constraints simultaneously, and it matches how OSM (nodes/ways/tags + history), GeoNames (feature codes + alternate names), and bitemporal research systems separate evidence from belief. Cost is complexity, which is managed through views and published projections rather than schema compromise.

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
