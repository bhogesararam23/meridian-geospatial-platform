# Execution journal

## 2026-12-13 (architecture evolution / multi-language)

Started from verified `71b6976` on `origin/main`. Landed through `542ee81` (see `git log`).

**Routing artifacts:** `ObjectStore.get_key`, `package.publish` / `load_from_store` / `from_generation`; Delaware active generation published (`routing/graph/93074ba3…`, 15.5 MiB). Opt-in workflow stage `routing_package`. Online vs offline Wilmington→Dover: Δ 13.6 m; online warm 3.55 s; offline warm 2.17 s.

**Architecture docs (PROPOSED):** `LANGUAGE_STRATEGY`, `TARGET_ARCHITECTURE`, `COMPONENT_BOUNDARIES`, `DATA_AND_COMPUTE_FLOWS`, `TECHNOLOGY_EVOLUTION`, `LANGUAGE_MIGRATION_LEDGER`, `RATE_LIMIT_REDESIGN`.

**Rust:** installed rustup; `native/rust/meridian-geo` haversine + Dijkstra; parity tests + `native-geo-quality` CI.

**Go:** installed Go 1.27.4; `native/go/meridian-hash` streaming SHA-256; parity + `native-go-quality` CI (sources briefly gitignored by mistake — fixed in `542ee81`).

**Gateway:** optional `MERIDIAN_RATELIMIT_RESERVE` (default 1). Single-process bench: reserve=1 324 rps → reserve=8 2896 rps (n=2000).

Not done: multi-worker RL load test, edge-fraction A*, spool activation, root LICENSE.

## 2026-12-13

Remote `main` was `bde192e18e2178818dad6c0c8beb7d1921cf1459` at the start of this pass. The open-source documents from that commit were not rewritten.

`scripts/registry_check.py` only warned when `licence_domain` was `osm` and `evaluation_only` was not true. `meridian/acquire/policy.py` already denies acquisition of the `osm` domain. The registry check now fails that card so CI matches the acquire gate. The two existing OSM cards already set `evaluation_only` to true.

`python scripts/registry_check.py` — 22 providers, 24 datasets, 17 acquisition-eligible, 0 errors, 0 warnings.

`python -m unittest tests.test_registry.RegistryCase.test_osm_without_evaluation_only_is_rejected tests.test_registry.RegistryCase.test_valid_evaluation_only_osm tests.test_registry.RegistryCase.test_valid_candidate_quarantined_rejected_deprecated` — 3 tests, OK.

Coverage database tests and a routing artifact export were not run in the registry pass.

The attribution query added `sum(GREATEST(st - sv, 0))` but still read staged and unserved cell counts from the old column positions. `tests.test_coverage_cells` on database `meridian_test` failed with Switzerland `unserved_cells` 2. After reading `r[4]` and `r[5]`, the same class passed: 8 tests, OK. `SELECT count(*) FROM entities` on the pilot database `meridian` was still 51246.
