# Spatial indexes: H3 / S2 vs Meridian coverage cells

**Status:** RESEARCH / PROPOSED. Does **not** replace `coverage_cells`
XYZ tiling. Hybrid identifiers remain authoritative until a migration ADR.

## CURRENT (Meridian)

Coverage aggregation uses zoom/x/y cells aligned with the tile matrix
(`meridian/coverage.py`, PostGIS). Tests:
`tests.test_coverage_cells`, `tests.test_coverage_attribution` (9 OK on
`meridian_test`, 2026-12-13).

## Candidates (external evidence)

| System | Cell shape | Hierarchy | Typical strength |
| --- | --- | --- | --- |
| **XYZ / quad** (CURRENT) | Square web-merc tiles | Exact 4-child roll-up | Matches Meridian tile pipeline; trivial zoom aggregation |
| **[H3](https://h3geo.org/docs/comparisons/s2/)** | Hexagon | ~7-child | Aggregation / flow modelling; equal-area-ish |
| **S2** | Square on sphere | Quad on cube-sphere | Region covering; spherical geometry |
| Geohash | Rect | Prefix | Human-readable prefixes; poor covering primitives |

Sources: [H3 vs S2](https://h3geo.org/docs/comparisons/s2/),
[CARTO spatial indexes](https://docs.carto.com/data-and-analysis/analytics-toolbox-for-postgresql/key-concepts/spatial-indexes),
[Feifke comparison](https://benfeifke.com/posts/geospatial-indexing-explained/).

## Recommendation (PROPOSED)

1. **Retain XYZ coverage cells** for product coverage maps that must
   align with PMTiles / MapLibre zooms.
2. Evaluate **H3 as an optional analytics layer** only if a concrete
   workload needs equal-area aggregation independent of mercator tiles
   (e.g. density comparisons across latitudes).
3. Do **not** merge H3 attributes into canonical entity IDs without an
   ADR and dual-write period.
4. S2 is interesting for spherical covering queries; PostGIS + geography
   already covers most Meridian needs — measure before introducing.

## Next experiments

- ~~XYZ DE bbox cell counts~~ — `benchmarks/xyz_cell_count_de.py`
  (z7=2, z9=6, z11=66 inclusive tiles). H3 polyfill still **not** run
  (no H3 dependency yet).
- Microbench: H3 res-7 polyfill of Delaware bbox vs XYZ z7 cell count.
- No dependency added until an experiment ticket owns the crate/Python
  binding and licence review (`docs/licensing/`).
