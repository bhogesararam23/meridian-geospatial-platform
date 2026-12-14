# ADR-0004 — Canonical geometry: WGS84 geographic coordinates, longitude-first, binary storage

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; research basis in GLOBAL_GEOMETRY_AND_CRS.md

## Context

The axis-order inconsistency (EPSG:4326 is lat/lon by authority; GeoJSON/PostGIS/web tooling are lon/lat) is the most common geospatial defect class. Web Mercator cannot represent poles and distorts area. Meridian needs one canonical geometry representation that is lossless globally and unambiguous at every codec boundary.

## Requirements and constraints

- Lossless global coverage including poles and antimeridian.
- Unambiguous CRS + axis order at every storage/API boundary.
- Analytic correctness (distance/area on ellipsoid) separate from display.
- Compatibility with PostGIS, GeoJSON, GeoPackage, vector tiles, Parquet.

## Options considered

### Option A — Canonical: WGS84 geographic (EPSG:4326 datum) stored longitude-first (OGC:CRS84 semantics), float64, binary WKB-derived; all planar work in per-region projected CRSs; geodesic via Karney/GeographicLib (PostGIS `geography`)
Matches GeoJSON/PostGIS conventions; globally lossless; simple mental model; everything else derived.

### Option B — Canonical projected CRSs per region (e.g., regional equal-area/UTM zones) with a global registry
Metre-accurate planar math natively, but fragments the canonical model by zone, complicates cross-region queries, and still needs a geographic interchange form — pushes complexity to every consumer.

### Option C — Web Mercator canonical (EPSG:3857)
Simplest for web rendering but cannot represent poles, is non-conformal, and its "metres" are false — disqualifying for an authoritative data foundation.

## Decision

Proposed: Option A, exactly as tabulated in GLOBAL_GEOMETRY_AND_CRS.md §3.1–3.3: lon/lat-first canonical storage; EPSG:3857 only as derived render artifact; polar stereographic for polar products; PROJJSON/WKT2 for CRS interchange (never bare EPSG codes); ellipsoidal height for Z with explicit vertical CRS metadata.

## Rationale

Option A is the only choice that is simultaneously lossless, globally singular, and compatible with the entire open geospatial toolchain. The axis-order hazard is controlled by making axis order a mandatory schema property and by permanent regression fixtures (G1–G10).

## Consequences
- Positive: one canonical form; correct geodesy; future-proof for polar/3D; matches PostGIS/GeoJSON/PROJ ecosystems.
- Trade-offs: planar operations require per-region projection discipline; canonical geometry cannot answer "distance" directly (must cast to geography) — documented and tested.
- Migration/compatibility: changing canonical CRS later is extremely expensive — hence prototype validation before freeze.
- Security/licensing/operations: none.
- **Antimeridian storage (issue #44):** canonical `geom` is cut at ±180 into MultiPolygon/MultiLineString (`derivation='antimeridian_cut'`); the verbatim source payload stays in `source_geometry_wkb`. Uncut crossings must not be stored as `validity='valid'`; if the cut fails, quarantine fail-closed.

## Validation plan

- Fixture suite G1–G10 implemented and passing through ingest→store→export→render.
- Prototype: partitioned PostGIS schema; verify geography-type query plans and index behaviour at synthetic scale.
- Confirm Rust geo-stack (e.g., `geo`, `geozero`, PROJ bindings) round-trips chosen encodings.

## Revisit conditions

- Evidence that a different canonical form materially improves a core workload (e.g., routing graph build) without breaking interchange.
- OGC/ISO publication of a successor global canonical geometry standard.
