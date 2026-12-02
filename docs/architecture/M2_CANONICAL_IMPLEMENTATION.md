# M2 Canonical Implementation — Design

**Status:** GEO-0004 working design (2026-12-02). Records decisions taken for the M2 build; ADRs remain `proposed` until prototype evidence justifies promotion.

## 1. Audit outcome — contradictions found and resolutions

| # | Issue found | Resolution |
|---|---|---|
| 1 | CANONICAL_GEOGRAPHIC_DATA_MODEL §6 says Observations carry "no transaction time" yet §3.6 says assertions carry both axes — consistent, but Observation "immutable" vs "new observation supersedes their use" needed a mechanism | Implemented as: observations immutable; assertion carries the temporal axes and links to observations |
| 2 | ADR-0003 lists `recorded_at/superseded_at` while §6 uses `[recorded_at, superseded_at)` range semantics | Use `recorded_at` + `superseded_at` (NULL = current) columns; valid time as `[valid_from, valid_to)` with `valid_to` NULL = open |
| 3 | Model §3.7 requires candidate_match links bitemporal | `candidate_matches` table with same bitemporal columns |
| 4 | ADR-0006 storage is `proposed`; M2 needs a real store | Postgres+PostGIS selected for implementation per ADR-0006 Option A; ADR stays `proposed` until benchmarks |
| 5 | Representation "attributes are resolved materializations" vs "every canonical attribute traces to ≥1 assertion" | Store resolved attributes JSONB on representation + `representation_assertion_links` so every value is traceable |
| 6 | Merge "rewrites relationships with provenance" could be read as mutation | Relationships are never mutated; merge creates ChangeEvent + new relationships on successor; predecessor keeps history via supersession |
| 7 | ADR-0002 public ID form `mer:entity/<uuid>` — chosen | Implemented; internal = UUIDv7 text, public = `mer:entity/<uuid>` |

## 2. Language decision

**Python 3.13 core retained.** Justification: M1 pipeline, registry validator, and test infrastructure are Python; the domain is I/O- and correctness-bound, not CPU-bound at M2 scale; shapely 2.1.x provides GEOS validity/predicates; psycopg 3 gives first-class Postgres/PostGIS access incl. server-side cursors and copy. Rust would add a second toolchain, FFI boundary, and migration cost with no demonstrated bottleneck — deferred until profiling shows a hot path. If a bounded Rust component is later justified (e.g., bulk WKB decode), it must have a documented integration contract.

## 3. Persistence decision

**PostgreSQL 16 + PostGIS 3.4** (pinned image `postgis/postgis:16-3.4`). Evidence per ADR-0006: ACID canonical writes, GiST spatial indexes, `geography` for geodesic predicates, range types + exclusion constraints for bitemporal integrity, mature migrations tooling. Rejected alternatives: SQLite (no PostGIS, no concurrent writers semantics), lakehouse-first (serving tier needed anyway). Domain access goes through repository interfaces; PostGIS-specific semantics (geometry/geography, exclusion constraints) are intentionally NOT abstracted away.

## 4. Schema approach

Two layers, deliberately:

- **JSON Schemas** (`canonical/schema/*.schema.json`, Draft 2020-12): the *contract* — validated on every API boundary and in contract tests. Same tooling as `source-manifests/schema/`.
- **Postgres DDL** (`db/migrations/`): the *enforcement* — constraints, FKs, exclusion constraints, immutability triggers where practical.

Both are generated/maintained to agree; contract tests validate example payloads against schemas; DB tests validate constraints.

## 5. Bitemporal encoding

- Assertions/relationships/representations/candidate_matches: `valid_from`, `valid_to` (NULL=open, `[)` semantics), `recorded_at`, `superseded_at` (NULL=current).
- Fuzzy precision stored as `valid_from_precision`/`valid_to_precision` ∈ {day,month,year,decade,unknown} — bounds stored as dates; precision is metadata, never used to fabricate bounds.
- "Current" = `superseded_at IS NULL`. "As-of world-date D, as believed at T" = `valid_from <= D AND (valid_to IS NULL OR valid_to > D) AND recorded_at <= T AND (superseded_at IS NULL OR superseded_at > T)`. Half-open `[)` throughout.
- Overlap policy: multiple current assertions per (subject,predicate) are ALLOWED (disagreement is first-class); per-predicate uniqueness is enforced only where the domain declares single-valued (e.g., representation identity) via partial unique indexes.

## 6. Identity

- Internal IDs: UUIDv7 (RFC 9562) generated in Python (stdlib `secrets`/`time` — no dependency), monotonic per-process with random tail.
- Public ID: `mer:entity/<uuid>` derived, never stored as authority.
- `external_identifier_mappings`: (namespace, external_id, provider_id, entity_id nullable→source_record_id, status, valid_from/to, recorded_at/superseded_at). Conflicts detected by unique (namespace, external_id, validity) — overlapping validity for different entities = conflict → proposal/quarantine, never silent.
- Lifecycle: active/retired/merged/split/disputed on entity; merges/splits produce successor entities + ChangeEvents + `merged_into`/`split_from` relationships; predecessors are never deleted.

## 7. Geometry

- Canonical storage: PostGIS `geometry(Geometry,4326)` with **longitude-first** semantics (PostGIS 4326 is already lon/lat axis order in practice; we store GeoJSON-order coords and record `axis_order: "lon_lat"` explicitly per ADR-0004/CRS84).
- Every geometry payload: WKB hex at rest via PostGIS; GeoJSON at edges; PROJJSON for CRS interchange.
- `geometry_versions`: original_wkb + original_crs_declared + axis_order_declared + normalized geometry + transform metadata (proj version, operation) + validity (OGC via shapely) + derivation parent link. Invalid input preserved verbatim in `source_geometry_wkb` + `validity='invalid_quarantined'`; repair creates a NEW geometry_version.
- Unknown CRS → `crs_status='unknown'`, excluded from spatial ops (documented, tested).
- Antimeridian: canonical storage keeps cut-at-meridian convention; unwrapped-longitude processing forms are derivation artifacts only.

## 8. Extraction staging

`meridian/extract/`: adapters `geojson`, `csv` (configured lon/lat columns), producing immutable `source_records` rows keyed by (snapshot_sha256, adapter, adapter_version, source_native_id). Re-run same inputs → identical records, `ON CONFLICT DO NOTHING` idempotent. `extraction_runs` records run metadata (records processed/accepted/rejected, warnings, artifact refs). Extractors never touch canonical tables — output goes to staging only.

## 9. Proposal & policy pipeline

`proposals` (id, type, subject refs, payload JSONB validated against schema, licence_domains[], agent identity, version, confidence, idempotency_key UNIQUE, status, policy_version) → `proposal_verdicts` (independent immutable verdicts: validator identity, result, evidence) → deterministic `policy_decisions` (accept/reject/quarantine + reasons, reproducible) → on accept, `canonical_change_events` + application of the change inside one transaction.

Policy checks (deterministic, in order): schema validity → reference integrity → licence-domain compatibility → temporal consistency → geometry validity → duplicate proposal (idempotency key) → transition legality → contradiction detection → decision record. Quarantine on unresolved contradiction or licence ambiguity.

## 10. Licence-domain inheritance

Every canonical-mutable record carries `licence_domains[]` propagated from its SourceRecord(s)/proposal evidence. Publication eligibility = intersection across contributing domains; an entity fed by osm-domain evidence retains `osm` in its domain set forever. Mixed-domain entities are storable but flagged; no code path may drop a restrictive domain. Retrospective licence downgrade → ChangeEvent + domain-set recompute (recorded, not silent).

## 11. API

`meridian/domain/` service layer: typed request/response dataclasses (`api_v1`), transport-independent. HTTP transport deliberately absent in M2 (internal API only); a thin ASGI wrapper can come later without touching domain logic.

## 12. Concurrency & idempotency

- DB constraints are the authority: UNIQUE on idempotency keys, external-ID validity, proposal idempotency; exclusion constraints where single-current-interval is required.
- Application uses SERIALIZABLE or explicit row locks for merge/proposal-apply paths; tests cover duplicate submissions and concurrent conflicting writes.
- Failed transactions roll back fully — tested.

## 13. Deferred / NOT RUN policy

DB integration tests run against the Docker PostGIS when available; if unavailable they are reported NOT RUN with the exact command. In-memory repository implements the same contract for the full offline suite — it is a test double, not a production backend, and is labelled as such.
