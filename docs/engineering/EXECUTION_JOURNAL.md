# Execution journal

## 2026-12-13 (architecture evolution / routing package)

Verified HEAD at session start against `origin/main` (`71b6976…` family). Implemented content-addressed routing package publish: `ObjectStore.get_key`, `meridian.routing.package.publish` / `load_from_store` / `load_generation`, `OfflineRoutingService.from_generation`. Durable locator is `stats.package.key` (`routing/graph/<sha256>.mrgpkg.json.gz`), not a developer absolute path and not graph JSONB.

Published active Delaware generation `8bfb4d19-fbca-460b-a47a-78735c7d1109` into `data/artifacts` (local store). Package 15,495,435 bytes; publish ~29.9 s; offline load ~11.5 s; offline Wilmington→Dover route distance_m≈84551 in ~3.6 s.

Wrote PROPOSED architecture docs: `LANGUAGE_STRATEGY`, `TARGET_ARCHITECTURE`, `COMPONENT_BOUNDARIES`, `DATA_AND_COMPUTE_FLOWS`, `TECHNOLOGY_EVOLUTION`, `LANGUAGE_MIGRATION_LEDGER`. Host has no `rustc`/`cargo`/`go`.

`MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_routing_package.PackageExportDbTest.test_publish_records_content_addressed_key tests.test_storage.LocalStoreTest.test_get_key_roundtrip` — OK.

## 2026-12-13

Remote `main` was `bde192e18e2178818dad6c0c8beb7d1921cf1459` at the start of this pass. The open-source documents from that commit were not rewritten.

`scripts/registry_check.py` only warned when `licence_domain` was `osm` and `evaluation_only` was not true. `meridian/acquire/policy.py` already denies acquisition of the `osm` domain. The registry check now fails that card so CI matches the acquire gate. The two existing OSM cards already set `evaluation_only` to true.

`python scripts/registry_check.py` — 22 providers, 24 datasets, 17 acquisition-eligible, 0 errors, 0 warnings.

`python -m unittest tests.test_registry.RegistryCase.test_osm_without_evaluation_only_is_rejected tests.test_registry.RegistryCase.test_valid_evaluation_only_osm tests.test_registry.RegistryCase.test_valid_candidate_quarantined_rejected_deprecated` — 3 tests, OK.

Coverage database tests and a routing artifact export were not run in the registry pass.

The attribution query added `sum(GREATEST(st - sv, 0))` but still read staged and unserved cell counts from the old column positions. `tests.test_coverage_cells` on database `meridian_test` failed with Switzerland `unserved_cells` 2. After reading `r[4]` and `r[5]`, the same class passed: 8 tests, OK. `SELECT count(*) FROM entities` on the pilot database `meridian` was still 51246.
