# Data and compute flows

**Status:** CURRENT flows with TARGET annotations.  
**Companions:** [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md), [../current/STORAGE.md](../current/STORAGE.md).

## Ingestion flow (CURRENT)

```
dataset card → acquire → immutable archive (sha256)
  → extract adapter → staging / proposals
  → canonical tables (entities, assertions, geometry_versions)
  → quality assessments
  → release build → object store artifacts + release_artifacts rows
  → activate (single active release policy where applicable)
```

## Tile flow (CURRENT)

```
pinned release GeoJSON artifact
  → tile_plan → partition children (MERPT1 parts in object store)
  → optional TileSpool NDJSON (memory bound)
  → MVT encode (BUILD_VERSION 1.4 canonical property key order; tiles carry population and feature_code)
  → tile_assemble → PMTiles in object store (decoded MVT layer ids
                    recorded in archive metadata and tileset manifest).
                    A same-release rebuild whose zoom set or
                    BUILD_VERSION differs from the registered default
                    key publishes under a distinct tileset_key.
  → tileset activate
  → tile service Range/ETag; TileJSON vector_layers come from the
    manifest, or from archive discovery when the stored layer list is empty
    (legacy assembled tilesets). A synthetic `feature` layer is advertised
    only when neither source yields a layer id.
```

TARGET: partition encode workers may move to Rust (dual-run structural
parity harness exists); assemble/activate stay orchestration. Spool
candidates `spool13`/`spool13r` (BUILD 1.3) are **built, not activated**;
tile payloads match the 1.2 spool candidate and decode-match the active
archive (`docs/engineering/SPOOL_BYTE_IDENTITY.md`).

## Routing flow (CURRENT + package publish)

```
TIGER (or other admitted road source)
  → routing_graph workflow → nodes/edges tables
  → validate → activate (one active generation)
  → optional: package.publish → object store key in stats.package
  → online RoutingService (PostGIS snap) OR OfflineRoutingService.from_generation
  → optional: export MRGBIN01 → meridian-geo edge-route-bin-server (opt-in)
```

Verified on Delaware active generation `8bfb4d19-…`: package key
`routing/graph/93074ba3…mrgpkg.json.gz`, 15,495,435 bytes, 167,746 nodes / 334,879 edges.
Load ~11.5 s, sample Wilmington→Dover offline route ~84.5 km (measured 2026-12-13).
Warm Rust mrgbin mean route ~0.076 s vs Python ~0.344 s (Δ 0 m; opt-in).

## Search flow (CURRENT)

```
canonical entities → search index build → search generation activate → /v1/search
reverse: point → analytic radius_bbox → GiST envelope OR → ST_DWithin geography
```

Antimeridian viewboxes split via `bboxutil.split_lonlat_bbox`. Proximity
envelopes use analytic δ-lat / `asin(sin δ / cos φ)` (`radius_bbox`), not
planar 111 km boxes.

## Compute placement (CURRENT opt-in + TARGET)

| Workload | Data in | Data out | Preferred compute home |
| --- | --- | --- | --- |
| Licence / policy gates | SQL + cards | pass/fail | Python (retain) |
| Geometry predicates batch | WKB/GeoJSON | booleans / indexes | Rust research (PIP even-odd/winding) |
| Sphere buffers / XT | lon/lat | AABB / metres | Python search + Rust CLI parity |
| Tile encode | release features | MVT bytes | Python CURRENT; Rust research (y-down) |
| Graph edge-fraction route | mrgpkg / mrgbin | path + segments | Rust opt-in; Python default |
| Acquisition fan-out | URLs | archive blobs | Go opt-in 0.1.4 (`verify_blob`); Python default |
| Ranking | docs | hits | Python retained (haversine absolute cost low) |
| Graph connectivity QC | mrgbin | component stats | Rust CLI (`graph-connectivity`) |
| Restrictions | JSON sidecar (+ optional nodes lon/lat) | blocked turns | Rust opt-in (bearing-aware when coords present) |
| Coverage cells | staged/search points | cell counts | SQL + `append_points` incremental |
| Map render | tiles | pixels | TypeScript WebGL2 |
| Offline snap | coords + query | fraction + distance | Planar CURRENT; sphere XT research (high-lat Δ) |

## Coverage flow (CURRENT)

```
staged source points OR active search documents
  → coverage.build_staged / build_search_layers (full snapshot)
  → optional coverage.append_points (delta upsert + coarser rebuild)
  → cell_grid / attribution queries → gateway /v1 coverage

refresh_snapshot workflow (opt-in):
  acquire → stage → reconcile → coverage
  coverage no-ops unless input.update_coverage=true
  features + no coverage_points → build_staged
  features + coverage_points    → append_points (same snapshot must exist)
```

## Search viewbox (CURRENT)

```
bbox / viewbox query param: min_lon,min_lat,max_lon,max_lat
  → if min_lon <= max_lon: one AABB
  → if min_lon > max_lon: antimeridian wrap → two AABBs
  → retrieve SQL OR across boxes; rank overlaps_any
```
