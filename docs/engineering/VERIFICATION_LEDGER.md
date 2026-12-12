# Verification ledger

| Date | Command | Result | Commit context |
| --- | --- | --- | --- |
| 2026-12-13 | `python -m unittest tests.test_gateway_touch tests.test_coverage_attribution tests.test_release_bounded tests.test_tile_spool tests.test_release_stream` | 10 tests, OK | before `bde192e` |
| 2026-12-13 | `python scripts/check_docs.py` | 0 errors, warnings only | `bde192e` |
| 2026-12-13 | `python scripts/registry_check.py` | 0 errors, 0 warnings, 24 datasets | this OSM registry change |
| 2026-12-13 | `python -m unittest tests.test_registry.RegistryCase.test_osm_without_evaluation_only_is_rejected tests.test_registry.RegistryCase.test_valid_evaluation_only_osm tests.test_registry.RegistryCase.test_valid_candidate_quarantined_rejected_deprecated` | 3 tests, OK | this OSM registry change |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_coverage_cells` | 8 tests, OK. Pilot `meridian` still 51246 entities | after the column-index fix |
