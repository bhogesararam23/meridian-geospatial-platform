# Quality, Testing, and Definition of Done

**Status:** Proposed baseline (GEO-0001). Geographic test requirements in §5 are mandatory for any task touching geometry, identity, licensing, or publication.

## 1. Definition of done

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

## 2. Test layers

1. **Unit and regression tests** — pure logic: parsers, geometry codecs, identity scoring, licence-domain rules.
2. **Property-based tests for invariants** — e.g., "any valid input produces a manifest whose domain tags resolve", "canonical writes are append-only", "round-trip encode/decode preserves geometry within tolerance".
3. **Fuzz testing** for untrusted parsers, archives, geometry inputs, and API payloads — mandatory for every format adapter.
4. **Integration tests** for ingestion, DB migrations, indexes, tiles, search, routing, and publication.
5. **End-to-end source-to-release-to-consumer tests** — a golden source flows through extraction → canonical → publication → rendered/downloaded artifact.
6. **Golden geographic fixtures** with documented provenance and rights — small, lawful, hand-verified geometries per feature class and edge case.
7. **Geographic/data/licensing tests** — §5 below.
8. **Performance benchmarks** for ingestion, indexes, tiles, geocoding, routing, and memory — recorded, not asserted.

## 3. Evidence

A test report includes exact command, environment/runtime, exit status, and result. A test not run is `NOT RUN`, not `PASS`. Flaky tests are recorded and investigated, not silently removed or weakened.

## 4. Independent review

High-impact changes receive separate adversarial review where practical — especially canonical schema changes, licence-domain logic, identity merge logic, and publication code. A second AI opinion is supplementary; it does not replace deterministic tests or independent source evidence. Adversarial review prompts must aim to falsify, not confirm.

## 5. Geographic test catalogue (mandatory fixtures)

Derived from GLOBAL_GEOMETRY_AND_CRS.md §5 and the data model invariants. Each fixture must exist before the relevant engine ships:

| # | Fixture | Assertion |
|---|---|---|
| G1 | Axis-order pair `POINT(11.575 48.137)` vs `POINT(48.137 11.575)` | Correct placement or explicit rejection through every codec path (WKT/WKB/GeoJSON/GPKG/EWKT/PROJJSON); ambiguous EPSG:4326-vs-CRS84 payload handled per declared metadata |
| G2 | Antimeridian polygon (Chukotka–Alaska / Fiji style) | Cut/unwrap convention round-trips all export formats; geodesic area within tolerance |
| G3 | Date-line-spanning road (179.9°E→−179.9°W) at pinned latitude (equator: ~22.2 km for 0.2°; fixture must state latitude and geodesic tolerance) | Length correct via geodesic and cut-space planar; renders correctly |
| G4 | Polar features (87°S, 80°N) | Correct placement in polar scheme; never clamped to ±85.05112878° |
| G5 | Invalid polygon (bow-tie, self-intersection) | Detected; repaired with provenance or quarantined; never silently stored |
| G6 | Antipodal geodesic | Karney path converges |
| G7 | Height-type confusion (orthometric tagged ellipsoidal) | Schema rejection or explicit conversion record |
| G8 | Shared-boundary simplification | No slivers/gaps between adjacent polygons |
| G9 | Planar-vs-geography predicate near poles | Geography path used for true predicates |
| G10 | Tile-boundary feature | Identical rendering in adjacent tiles |
| G11 | Entity lifecycle — all difficult cases: (a) boundary split/merge, (b) settlement annexation, (c) road realignment, (d) building demolish/rebuild, (e) river avulsion, (f) POI rebrand/close, (g) road rename (identity kept, attribute versioned), (h) road split into two routes (`split_from` lineage both successors), (i) duplicate source records for one feature (two SourceRecords preserved; single entity after accepted merge), (j) building footprint correction (representation version, not new identity), (k) boundary redraw vs redefinition distinction, (l) POI/category change (class is metadata, identity kept), (m) two sources describing same entity differently (`disputed` or policy-resolved, never silent), (n) source retrospectively discovered wrong (transaction-time supersession; wrong assertion preserved for "as-believed-at-T" queries) | Correct identity outcome per CANONICAL_GEOGRAPHIC_DATA_MODEL.md §9 incl. §9.7 |
| G12 | Bitemporal query | "As of world-date" and "as believed at T" return spec-correct results |
| G13 | Licence-domain crossing attempt | Quarantined/rejected per DATA_AND_LICENSING_POLICY.md §7 |
| G14 | Manifest completeness | Every published record resolves domain + attribution + licence evidence |
| G15 | Idempotent re-extraction | Same snapshot + adapter → identical assertions, no duplicates |
| G16 | OSM lineage reconstruction | Any OSM-derived published feature resolves to ODbL obligations |
| G17 | Mixed-domain entity publication | Entity spanning `domain:open`+`domain:osm` cannot appear in a `domain:open`-only product; derived observation inheriting OSM inputs carries `domain:osm` in its domain set (DATA_AND_LICENSING_POLICY.md §7.1) |
| G18 | Release rebuild reproducibility | Rebuilding a release from manifest + pinned inputs produces identical artifact hashes |
| G19 | Fuzzy/retroactive valid-time overlap | Overlapping current assertions resolve per policy or surface `disputed`; fuzzy bounds never guessed; "as-of" vs "current belief" queries return spec-correct distinct results |
| G20 | Polar TileMatrixSet (placeholder) | Deferred to M4 — polar tile scheme fixture added when the polar product is designed |

## 6. Geographic data quality metrics

Reported per region and per feature class — never collapsed into one global score:

- Coverage (entities per class per region vs reference where available)
- Completeness (required attributes present)
- Positional/attribute accuracy where authoritative reference exists
- Provenance completeness (every value traceable)
- Freshness (median age of underlying sources)
- Duplicate rates, identity errors (false merges/splits), unresolved `possibly_same_as` backlog
- Conflicted/disputed attribute counts
- Quarantined record counts by reason
- Rights-manifest completeness (100% of published records must resolve obligations)
- Reproducibility (rebuild release → identical artifact hashes)

Uncertainty and regional gaps must remain visible; do not hide them in aggregates.

## 7. Agent/pipeline quality gates

- Proposal schema validation, deterministic validators, independent verification for risk-class items (merges, splits, boundary changes, licence crossings, publication-affecting decisions).
- Model-output regression suite: golden extraction fixtures per adapter; model/prompt version pinned in every run record.
- Quarantine-queue SLA: items cannot silently expire; escalation policy documented.

## 8. Performance benchmarks

Record baseline and trend for: ingest throughput per adapter, canonical query latency (p50/p95/p99) at representative volumes, tile generation time per release region, geocode/routing latency once engines exist. Benchmarks are evidence for ADR revisit decisions, not vanity metrics.
