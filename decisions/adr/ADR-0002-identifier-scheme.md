# ADR-0002 — Identifier scheme: opaque internal IDs, stable public IDs, preserved external IDs

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; depends on ADR-0001

## Context

Meridian needs identifiers that are stable for decades, index-friendly at planet scale, opaque (not leaking source or sequencing semantics), citable by the public, and mappable to dozens of external ID namespaces (GeoNames, OSM, Overture/GERS, national authorities).

## Requirements and constraints

- Globally unique without coordination; time-ordered for index locality; URL/citation-safe public form; never reused; external IDs preserved even for merged/retired entities; support for entities that are points today and polygons tomorrow without ID change.

## Options considered

### Option A — UUIDv7 internal + `mer:` public canonical ID + `entity_external_id` mapping table
UUIDv7 (RFC 9562) gives time-ordered 128-bit IDs with native DB index locality; public form decouples citation from storage. External IDs live in a typed mapping table with namespace + validity.

### Option B — Semantic hierarchical IDs (e.g., `mer:country:FR`, `mer:place:kyoto`)
Human-readable, but requires a naming authority, breaks on renames/merges, leaks semantics, hard to guarantee global uniqueness pre-ontology.

### Option C — Adopt an external global reference system wholesale (e.g., Overture GERS, Who's On First, GeoNames IDs)
Fast bootstrap but cedes identity authority to a third party whose stability/licensing Meridian does not control — contrary to independence goal. Viable as *one* external namespace, not the internal scheme.

## Decision

Proposed: Option A. Internal UUIDv7; public canonical ID `mer:entity/<uuid>`; external IDs in `entity_external_id(entity_id, namespace, external_id, source_id, valid_time)`.

## Rationale

UUIDv7 is an IETF standard (RFC 9562), time-ordered, and supported by mainstream databases/libraries. Decoupling public ID from internal storage permits future storage evolution. External-ID preservation is mandated by AGENTS.md §5 regardless of internal scheme.

## Consequences
- Positive: future-proof, citation-safe, no central naming authority, supports merge/split lineage via relationships not ID mutation.
- Trade-offs: public IDs are opaque (UX cost — mitigated by names/search, not IDs); UUIDv7 requires RFC 9562-compliant generation (monotonicity within a millisecond needs care under parallel agents — enforce per-writer sequence or accept non-monotonic same-ms IDs).
- Migration/compatibility: IDs are permanent once published; mistakes are costly — hence `proposed` until M2 prototype.
- Security/licensing/operations: none significant; external IDs carry their own licence obligations via source lineage.

## Validation plan

- Prototype ID generation under concurrent writers; verify uniqueness + index locality.
- Confirm every target DB/engine (PostGIS, Parquet, tile attributes, APIs) round-trips the chosen textual form.

## Revisit conditions

- A published external ID standard emerges that Meridian should adopt as canonical (e.g., if GERS matures into a neutral, licensed, stable registry).
- UUIDv7 library support gaps in the chosen Rust/service stack.
