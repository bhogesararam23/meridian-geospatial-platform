# Global Geometry and Coordinate Reference Strategy

**Status:** Proposed baseline (GEO-0001). Binding choices are recorded as ADR-0004 (canonical CRS/storage, `proposed`) and ADR-0005 (spatial partitioning/indexing, `deferred` pending prototype criteria).
**Research basis:** `docs/research/memos/TRACK-C-CRS-GEOMETRY.md` (full primary-source citations); synthesis in `docs/research/COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md`. Access date for all external sources: 2026-12-02.

## 1. Problem

A global mapping platform cannot treat Web Mercator as its geometric foundation. This document defines: what coordinate/geometry representations Meridian stores, processes, and renders; how it handles the failure modes that break naive global systems; and which edge cases must be tested forever.

## 2. Verified facts that constrain the design

These are drawn from primary sources (EPSG registry, RFC 7946, PROJ/PostGIS docs, Karney 2013, OGC specs). Full citations live in the research memo.

1. **EPSG:4326 axis order is latitude-first** by authority definition, while GeoJSON (RFC 7946), PostGIS, PROJ pipelines, and most web tooling use longitude-first. `OGC:CRS84` is the same datum with lon/lat order. This is the single most common geospatial defect class — WMS 1.1.1 vs 1.3.0 disagree on it; PROJ's own FAQ acknowledges most GIS software ignores authority axis order.
2. **EPSG:3857 (Web Mercator)** is limited to ±85.05112878° latitude, uses spherical formulas on ellipsoidal coordinates (not conformal), and its metre units are not ground metres away from the equator. It cannot represent the poles or most of the polar caps. It remains the de facto web display standard across major providers (reported; per-vendor documentation).
3. **Geodesic math:** PostGIS `geography` uses GeographicLib/Karney algorithms (~15 nm accuracy on WGS 84, converges for antipodal points; Vincenty fails near-antipodal). GEOS does not support `geography`.
4. **Antimeridian:** RFC 7946 requires antimeridian-crossing lines to be split; planar lon/lat space wraps incorrectly across ±180°. Google's S2 discussion documents the production approach (cut geometries at the antimeridian).
5. **Global discrete grids:** S2 (Google, Apache-2.0, Hilbert-ordered 64-bit cell IDs, cube-face decomposition — pole-safe by construction) and H3 (Uber, Apache-2.0, icosahedron + aperture-7, 16 resolutions, ~7× area reduction per level, exactly 12 pentagons per resolution, cell areas vary ~2×). Geohash degenerates near poles and has poor antimeridian adjacency.
6. **Precision:** IEEE-754 double resolves ~1e-11° (~µm) nominally — adequate for storage; accumulated error matters in iterative algorithms. Vector tiles quantize to a local grid (default extent 4096) — quantization is a feature at render time, not storage.
7. **Vertical:** ellipsoidal height (GNSS-native) vs orthometric height (EGM2008 = EPSG:3855 supersedes EGM96 = EPSG:5773; geoid undulation ±100 m). Mixing them without conversion metadata is a real defect class.
8. **Validity:** OGC Simple Features defines polygon validity; PostGIS `ST_IsValid`/`ST_MakeValid` (GEOS) is the reference. Invalid input must be repaired with provenance or quarantined — never silently stored.
9. **Simplification** must be topology-preserving when features share edges, and performed in a metre-based CRS — never in degrees.

## 3. Canonical geometry architecture

Three distinct geometry layers. They must never be conflated.

### 3.1 Canonical storage geometry

| Property | Decision (proposed) |
|---|---|
| CRS | WGS 84 datum ensemble, geographic (angular) coordinates — EPSG:4326-equivalent datum |
| Axis order | **Longitude-first everywhere internally** (OGC:CRS84 semantics). EPSG authority metadata retained as registry info, never trusted implicitly |
| Coordinate type | float64 storage (fixed-point int64 at ≤1e-7° acceptable alternative — open question) |
| Vertical | Optional 3rd ordinate = **ellipsoidal height** in metres; vertical CRS recorded per-geometry; orthometric heights only via explicit transform (EGM2008) |
| Encoding | Binary (WKB-derived) at rest; WKT/GeoJSON/PROJJSON only at API edges |
| CRS interchange | PROJJSON or WKT2 (encode axis order losslessly); never bare EPSG code + assumed order |
| Validity | OGC Simple Features validity enforced at ingest; repair recorded with provenance |
| Antimeridian | Canonical storage uses **cut-at-meridian** convention consistent with RFC 7946 for interchange; internally, unwrapped-longitude is permitted for processing where documented |

Rationale: lon/lat-first matches GeoJSON, PostGIS, and virtually all tooling; geographic coordinates are the only lossless global representation; everything else is derived.

**Source coordinates are evidence, not truth.** Every `SourceRecord`/`GeometryVersion` preserves the *original* coordinate payload and the publisher's *declared* CRS metadata verbatim, alongside Meridian's normalized interpretation. A label of "WGS84" on a source does **not** imply identical datum realization, epoch, or accuracy — EPSG:4326 is an ensemble whose realization (e.g., G1150) drifts over time, and many datasets carry metre-level errors despite the label. Therefore:

- Declared CRS metadata is stored as received and never silently "corrected".
- Every normalization records the transformation applied (declared CRS → canonical CRS84), including axis-order resolution decisions and the PROJ version/operation when a reprojection occurred.
- Declared-vs-observed discrepancies (coordinates outside plausible range, axis-order ambiguity, datum-shift residuals) are recorded on the record as quality observations — they are evidence for the identity/quality pipeline, not auto-fixes.
- Where realization/epoch matters (survey-grade or GNSS-derived data), the source's stated realization/epoch is preserved; if unstated, it is recorded as unknown — Meridian must not guess it.

### 3.2 Analytical processing geometry

- Distance, area, buffer, azimuth, containment on the ellipsoid → **geodesic path** (Karney/GeographicLib via PostGIS `geography` or equivalent library). Spherical approximations only for coarse global summaries with explicit tolerance.
- Polygon overlay at scale → project to equal-area or locally appropriate CRS first; never trust planar ops in degrees globally.
- Per-region working CRS assignment: UTM mid-latitudes, polar stereographic ≥60°, national grids where licensing permits.
- Topology (shared boundaries) is maintained in projected working CRSs per region, not in global 4326.

### 3.3 Rendering geometry

- Web/Mercator viewers: EPSG:3857 tile pyramid (MVT/PMTiles), quantized to tile extent. **Display-only artifact**, generated at publish time from canonical geometry, never stored as canonical.
- Polar products: polar stereographic tile scheme (EPSG:3413/3031 lineage) — required because Mercator tiles are blind above ~85°.
- Global reference/atlas views: equal-area projection (e.g., EPSG:6933) to avoid Mercator's area distortion.
- A Meridian TileMatrixSet covering polar regions is an open design question (custom OGC TileMatrixSet vs S2-cell-based rendering).

## 4. Spatial indexing and partitioning

- **Transactional queries:** PostGIS `geometry` + GiST (planar lon/lat predicates) for bbox/range; `geography` + index for true geodesic predicates.
- **Derived partition/index keys:** H3 or S2 cell columns for global partitioning, caching, and distribution. **Open decision: H3 vs S2** — H3 has PostGIS extension, BigQuery/dbt integrations, and ecosystem momentum; S2 has Hilbert-ordered 64-bit IDs excellent for range scans and native pole handling. Prototype both before freezing (ADR-0005).
- Geohash rejected for canonical partitioning (polar degeneration, poor adjacency).
- Partitioning by spatial cell × release generation is the single most consequential early physical-design decision — it shapes every index and query plan. Must be prototyped before M2 schema freeze.

## 5. Edge cases and mandatory test cases

These become permanent regression tests (see QUALITY_AND_TESTING.md §geographic):

1. **Axis-order regression:** ingest `POINT(11.575 48.137)` (lon/lat Munich) vs `POINT(48.137 11.575)` through every codec path (WKT, WKB, GeoJSON, GeoPackage, EWKT, PROJJSON); assert correct country placement or explicit rejection of mislabeled CRS. Include a deliberately ambiguous `EPSG:4326`-vs-`CRS84` payload.
2. **Antimeridian polygon:** Russia/Chukotka–Alaska or Fiji-style polygon spanning ±180°; assert cut/unwrap convention round-trips through every export; geodesic area matches reference within tolerance.
3. **Date-line-spanning road:** 179.9°E → −179.9°W renders as ~20 km, not ~40,000 km; length correct via geodesic and via cut-space planar.
4. **Polar feature:** 87°S station / 80°N Svalbard feature — correctly placed in polar scheme; never silently clamped to ±85.05112878°.
5. **Invalid polygon:** bow-tie/self-intersection → detected, repaired with provenance, or quarantined; never silently stored.
6. **Antipodal geodesic:** near-antipodal points converge (Karney); Vincenty-class failures must not occur.
7. **Height-type confusion:** orthometric height tagged ellipsoidal → schema rejection or explicit conversion record.
8. **Shared-boundary simplification:** independently simplified adjacent polygons must not create slivers/gaps (topology-preserving simplification).
9. **Predicate correctness:** `ST_Intersects` planar-in-4326 vs `geography` near poles — geography path required for true predicates.
10. **Tile-boundary artifacts:** features crossing tile edges render identically in adjacent tiles (buffered clipping).

## 6. Formats at the geometry boundary

| Context | Format |
|---|---|
| Canonical storage | Binary WKB-derived geometry + explicit CRS/axis/height metadata columns |
| APIs / interchange | GeoJSON (RFC 7946, lon/lat, document height semantics) |
| CRS interchange | PROJJSON / WKT2 — never bare EPSG codes |
| Offline packages | GeoPackage (OGC 12-128r19, v1.4.0) — binary header + WKB |
| Tiles | MVT/PMTiles (render only, quantized) |
| Analytics | GeoParquet (see STORAGE doc / ADR-0006) |

## 7. Open questions

- H3 vs S2 vs dual-index transition strategy.
- Fixed-point vs float64 canonical storage (size vs simplicity).
- Meridian TileMatrixSet design covering polar regions; whether to publish an OGC-standard polar tileset.
- Vertical datum policy for v1: ellipsoidal-only vs orthometric support scope.
- Whether canonical geometry stores Z always-optional or per-class mandatory.
- Datum realization policy: WGS84 ensemble is a moving target (G1150 etc.); whether to pin a realization for high-precision work.

## 8. What must be prototyped before freezing

1. PostGIS partitioned schema with spatial cell keys at synthetic planet-scale volume — measure index build/maintenance cost.
2. Antimeridian + polar fixture suite run through full ingest→store→export→render pipeline.
3. H3 vs S2: benchmark candidate-generation blocking for entity matching (M2 dependency).
4. GeoPackage round-trip of antimeridian geometry (SQLite storage of cut geometries).
