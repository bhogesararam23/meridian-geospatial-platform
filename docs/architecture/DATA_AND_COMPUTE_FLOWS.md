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
  → MVT encode (BUILD_VERSION 1.3 canonical property key order)
  → tile_assemble → PMTiles in object store
  → tileset activate
  → tile service Range/ETag
```

TARGET: partition encode workers may move to Rust (dual-run structural
parity harness exists); assemble/activate stay orchestration. Spool
candidate remains **built, not activated** until a 1.3 rebuild matches
a fresh direct archive (`docs/engineering/SPOOL_BYTE_IDENTITY.md`).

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
```

## Compute placement (CURRENT opt-in + TARGET)

| Workload | Data in | Data out | Preferred compute home |
| --- | --- | --- | --- |
| Licence / policy gates | SQL + cards | pass/fail | Python (retain) |
| Geometry predicates batch | WKB/GeoJSON | booleans / indexes | Rust (proposed) |
| Tile encode | release features | MVT bytes | Python CURRENT; Rust research (y-down) |
| Graph edge-fraction route | mrgpkg / mrgbin | path + segments | Rust opt-in; Python default |
| Acquisition fan-out | URLs | archive blobs | Go opt-in; Python default |
| Ranking | docs | hits | Python retained (haversine absolute cost low) |
| Graph connectivity QC | mrgbin | component stats | Rust CLI (`graph-connectivity`) |
| Restrictions (absolute) | JSON sidecar | blocked turns | Rust opt-in; bearing-aware deferred |
| Map render | tiles | pixels | TypeScript WebGL2 |
