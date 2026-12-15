# Work log — GEO-0004

## 2026-12-02 — Baseline verified, task started

- `main` @ `0be8af7` = remote; clean tree.
- Environment: Python 3.13.5, shapely 2.1.2 present, psycopg 3.2.9 installed, Docker Desktop started, postgis/postgis:16-3.4 pulled.
- Plan: audit docs → task packet → design doc → canonical schemas → ids/bitemporal/geometry → Postgres migrations → extraction staging → proposal/policy → provenance/licence domains → domain API → tests/benchmarks/observability → 3 adversarial reviews → docs/status/report.

## 2026-12-02 — Implementation

- Commits: `fe6c78a` (packet/design/env/migrations/db.py), `f5bd0fd` (canonical layer: ids, geometry, 18 schemas, service, policy, proposals, extract), `65894ee` (64 M2 tests + clock_timestamp fix), `6c13935` (CLI, observability, benchmarks), `6e17c69` (CI PostGIS + pinned deps), `758ab93` (docs + status).
- Bugs found by real testing: migration/schema_migrations duplication, ON CONFLICT partial-index inference, `now()` tx-time collapse → `clock_timestamp()` (migration 0003), quarantined→accepted transition missing, UUID JSON serialization, verdict fail ordering, geometry_meta WKB parsing.
- Environment notes: port 5432 occupied by another project → compose uses 55432; Docker Desktop required manual start.
- Benchmarks: `benchmarks/RESULTS_M2.md` — extraction ~427 rec/s, assertions ~416/s, proposals ~41/s, bitemporal p50 5.3ms, spatial p50 0.7ms.
- Tests: 195 total pass locally (122 M1 + 73 M2) against real PostGIS.
- ADR-0005 (H3 vs S2): prototype NOT built — neither h3 nor s2 library is a project dependency; decision remains deferred per ADR, documented in PERFORMANCE.md as next-milestone evidence task.
- Adversarial reviews 1–3 launched (data-model, db/security, E2E).

## 2026-12-02 — Adversarial review remediation (commit 063f146)

- All three review passes returned findings; Critical/High remediated:
  - Licence-domain laundering closed: every `_apply_*` path now unions
    proposal + participant/evidence domains; `domain_evidence_compat`
    policy check quarantines disjoint-domain claims; merge/split union
    all participant domains (osm lineage survives).
  - `representation_assertion_links` PK crash fixed (migration 0004:
    surrogate link_id PK, nullable attribute_key).
  - Canonical-status writes gated: `CanonicalService(trusted=True)` only
    inside ProposalService; public methods reject accepted/confirmed/
    superseded statuses.
  - Blind merge fixed: survivor inherits unioned domains; predecessor
    assertions/representations visible via `_entity_family` lineage;
    merge_propose now records candidate possibly_same_as relationships.
  - Split requires ≥2 parts (policy + apply); merge requires ≥2 distinct
    active entities; single-element no-ops rejected.
  - `representation_add` validates geometry_version existence/validity/
    crs_status/entity-ownership at policy time.
  - Apply-time exceptions record explicit `failed` decision + status;
    `failed` is re-decidable (savepoint-safe, no outer-tx destruction).
  - `entity_create` requires evidence (source_record_id or attributes);
    provenance_links written on every acceptance path.
  - Idempotency-key reuse with different payload → Conflict (payload_hash).
  - snapshot_sha256 verified against payload bytes in extraction runner.
  - Migration 0004: valid-period exclusion constraints, entity_class
    CHECK, status_changed_at, mapping licence_domains, immutability
    triggers on provenance_links/quality_assessments.
- Bugs found by new tests: `str(None)` uuid crash in domain-evidence
  check; trusted-flag whitelist gap for canonical statuses; fixture
  attribute assertions polluting bitemporal counts (tests filter by
  predicate now).
- Deferred/documented: verifier_id independence is unauthenticated
  string compare (single trust domain in M2); provenance_links is
  polymorphic so no FK — type vocabulary enforced at write path;
  immutability is trigger-level, not cryptographic (DBA bypass possible).
- Tests: 206 pass (195 + 11 new regression tests in
  tests/test_review_regressions_db.py).
