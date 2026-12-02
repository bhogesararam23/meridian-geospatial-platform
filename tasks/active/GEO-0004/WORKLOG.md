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
