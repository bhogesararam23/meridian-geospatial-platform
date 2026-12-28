# Internal Domain API (M2 / GEO-0004)

Transport-independent service layer in `meridian/canonical/`. No HTTP
exposure in M2 — a thin transport can wrap these later without touching
domain logic. All IDs validated; payloads schema-checked at boundaries.

## CanonicalService (`meridian/canonical/service.py`)

Evidence/staging writes (direct, non-canonical):
- `record_observation(observer, method, method_version, ...)` → id
- `record_assertion(subject_type, subject_id, predicate, value|object_*,
  valid_from/to(+precision), confidence, origin_*, licence_domains)` → id
- `record_assertions(rows)` → ids; same validation as `record_assertion`,
  one insert batch
- `record_relationship(rel_type, subject_id, object_id, status='candidate',...)`
- `map_external_id(namespace, external_id, entity_id|source_record_id, ...)`
- `begin_extraction(...)` / `record_source_record(...)` / `finish_extraction(...)`
- `record_source_records(rows, ...)` → count of new rows; one statement,
  all-or-nothing. `run_extraction` stages in batches of `STAGE_BATCH` and
  replays a refused batch record by record under savepoints, so a value the
  database rejects is counted in `records_rejected` and the run completes
- `add_geometry_version(entity_id, GeometryInput, ...)` → normalized,
  validity-checked, quarantines invalid/unknown-CRS verbatim

Queries:
- `get_entity(entity_id)`, `get_entity_by_public_id(mer:entity/<uuid>)`
- `assertions_for(subject_type, subject_id, as_of_world, as_of_tx,
  include_superseded)` — bitemporal
- `representations_for(entity_id, as_of_world, as_of_tx)`,
  `current_representation(entity_id)`
- `geometry_versions_for(entity_id, as_of)`
- `resolve_external_id(namespace, external_id, as_of)`
- `provenance_for(from_type, from_id, direction, depth)`
- `change_history(entity_id, limit)`
- `link(from_type, from_id, to_type, to_id, relation)`

Registry anchors: `upsert_source/dataset/release/asset`.

## ProposalService (`meridian/canonical/proposals.py`)

- `submit(proposal_type, payload, licence_domains, agent_id,
  idempotency_key, ...)` → idempotent (same key → same proposal)
- `record_verdict(proposal_id, verifier_id, verifier_version, verdict,
  findings, evidence_refs)` — immutable, unique per verifier
- `verdicts_for(proposal_id)`
- `decide(proposal_id)` → policy evaluation + verdict gate + atomic apply;
  idempotent on decided proposals. Each decision commits on its own. An
  `entity_create` apply sends its inserts through a libpq pipeline and
  synchronises before the apply step ends, so a database error still rolls
  back the whole apply and records `failed`. Other proposal types are not
  pipelined. `benchmarks/bench_decide.py` measures this path on a scratch
  database
- `get_proposal(proposal_id)`

## Errors

`DomainError` (validation), `NotFound`, `Conflict` — all in service.py.

## Versioning

Schemas carry `schema_version: "1.0"`; policy carries `policy_version`
(`policy/1.1`); adapters carry `adapter_version` + `schema_map_version`.
Backwards compatibility: additive optional fields only within a major
schema version; breaking changes require a schema version bump + new
migration.
