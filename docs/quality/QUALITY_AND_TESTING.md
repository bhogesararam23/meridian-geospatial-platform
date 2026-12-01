# Quality, Testing, and Definition of Done

## Definition of done

A change is done only when:
- Acceptance criteria are met.
- Tests are added/updated for behaviour changes.
- Relevant checks actually run.
- Formatting, lint, type checks, and build pass where configured.
- Failure paths and edge cases are considered.
- Documentation/contracts match behaviour.
- Final diff has no accidental files, secrets, restricted data, or unrelated refactors.
- Exact commands and actual results are recorded.
- Tests not run are explicitly marked `NOT RUN`.
- Known limitations and risks are disclosed.

## Test layers

1. Unit and regression tests.
2. Property-based tests for invariants.
3. Fuzz testing for untrusted parsers, archives, geometry, and API inputs.
4. Integration tests for ingestion, DB migrations, indexes, tiles, search, routing, and publication.
5. End-to-end source-to-release-to-consumer tests.
6. Golden geographic fixtures with documented provenance and rights.
7. CRS/axis-order, antimeridian, polar, topology, precision, geometry, identity, temporal, and licence tests.
8. Performance benchmarks for ingestion, indexes, tiles, geocoding, routing, and memory.

## Evidence

A test report includes exact command, environment/runtime, exit status, and result. A test not run is `NOT RUN`, not `PASS`. Flaky tests are recorded and investigated, not silently removed.

## Independent review

High-impact changes should receive separate adversarial review where practical. A second AI opinion is supplementary; it does not replace deterministic tests or independent source evidence.

## Geographic data quality

Report coverage, completeness, positional/attribute accuracy where reference data exists, provenance, freshness, duplicate rates, identity errors, unresolved conflicts, quarantined records, rights-manifest completeness, and reproducibility by region and feature class.

Do not hide uncertainty or regional gaps in one aggregate score.
