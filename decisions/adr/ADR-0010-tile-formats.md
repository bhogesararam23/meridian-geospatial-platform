# ADR-0010 — Tile pipeline and distribution formats: MVT + PMTiles

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; feeds M4; research basis in engines/storage memos

## Context

Meridian needs vector tile generation and distribution for its own renderer and developer APIs. The format choice affects renderer compatibility, CDN economics, offline packaging, and update model.

## Requirements and constraints

- Open, documented spec; compatible with MapLibre-class renderers; CDN-friendly immutable distribution; supports versioned releases; offline bundling; polar coverage eventually (beyond Web Mercator limits — flagged as open design question); reasonable generation cost at planet scale.

## Options considered

### Option A — Mapbox Vector Tile (MVT) spec as interchange + PMTiles as primary static distribution + dynamic serving (ST_AsMVT-class) for near-real-time
MVT is the de facto open vector tile standard with the broadest renderer support; PMTiles gives single-file immutable archives served via HTTP Range Requests from object storage/CDN; dynamic serving covers mutable layers.

### Option B — MBTiles (SQLite tile containers)
Same conceptual model but SQLite overhead, weaker compression, poorer range-request friendliness; PMTiles has effectively superseded it for new work — rejected for new artifacts (may read legacy).

### Option C — Custom binary tile format
Maximum control but forfeits renderer ecosystem compatibility — rejected unless MVT proves insufficient (no evidence of that today).

## Decision

Proposed: Option A. MVT spec for tile encoding; PMTiles v3 for static/release distribution; dynamic tile endpoints for mutable or near-real-time layers; GeoPackage for offline vector bundles (with embedded PMTiles/COG for heavy content). Tile generation architecture follows the Planetiler-style sort-and-stream pattern (two-pass source read, external sort by tile ID, parallel encode) as a proven planet-scale design — implement natively or as a profile first, decided at M4.

## Rationale

MVT+PMTiles is the industry-converged open stack (Protomaps, Planetiler, MapLibre ecosystem); it aligns perfectly with Meridian's immutable-release governance (tiles are release artifacts). The polar-coverage gap is real but orthogonal — it requires a second TileMatrixSet/projection scheme, not a different format.

## Consequences
- Positive: renderer compatibility (MapLibre GL JS/Native); CDN economics (range requests, no per-tile request fees); immutable versioned artifacts; offline bundling path.
- Trade-offs: MVT quantization loses precision (acceptable — render artifact); PMTiles is read-only (regenerate per release — matches release model); Web-Mercator tiling blind above ~85° until polar scheme added.
- Migration/compatibility: tile schema (layer/property names) is a public contract once published — version it.
- Security/licensing/operations: MVT spec and PMTiles spec are open; tile content inherits source licence domains — manifest must record domain composition per tileset.

## Validation plan

- M4 prototype: generate tiles for one region from a Meridian release; render in MapLibre GL JS; verify attribute/domain filtering and polar-region handling plan.
- Measure generation throughput vs Planetiler baseline on equivalent data.

## Revisit conditions

- OGC 3D Tiles or successor standard reaches maturity and Meridian commits to 3D city-scale products.
- A licence-incompatible constraint emerges on MVT/PMTiles specs (both currently permissive).
- Polar product requirements force format-level changes (unlikely — format is projection-agnostic).
