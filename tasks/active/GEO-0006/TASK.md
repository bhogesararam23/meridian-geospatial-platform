# GEO-0006 — M4: Global Tile Infrastructure, Release Distribution and Original Renderer Prototype

**Status:** in_progress
**Branch:** `main` (direct-to-main policy)
**Start SHA:** `2f46edf` (verified = origin/main at task start)

## Scope

Canonical release → tile prep → tile generation → immutable tile archive
→ distribution → independent renderer → visible interactive map.

- A. Baseline audit + dependency map
- B. Portable artifact storage (local + S3-compatible + MinIO tests)
- C. Distributed worker execution + tile-job orchestration
- D. Tile matrices: Web Mercator XYZ + polar strategy + geometry prep
- E. MVT tile generation engine from pinned releases
- F. PMTiles packaging + TileJSON metadata
- G. Static (range) + dynamic tile serving
- H. Original renderer prototype (ADR: language/GPU decision)
- I. Real geographic coverage (additional eligible datasets)
- J. Geographic correctness regression suite
- K. Security/licensing/distribution isolation
- L. Performance benchmarks
- M. Operational tooling
- N. CI + 3 adversarial reviews + docs

## Environment notes (verified at start)

- Python 3.13; psycopg 3.2.9, shapely 2.1.2, pyarrow 24.0.0, pyshp 2.3.1,
  h3 4.2.1, s2sphere, boto3, fastapi, uvicorn, protobuf.
- Added for M4: pmtiles==3.8.1, mapbox-vector-tile==2.2.0, pyclipper 1.4.0.
- PostGIS container: 127.0.0.1:55432 (MERIDIAN_PG_PASSWORD=dev-local-only).
- Node.js available; NO Rust/C++/Emscripten toolchain → renderer ADR will
  record JS+WebGL2 prototype decision vs Rust/WASM long-term path.
- MinIO via docker for S3 integration tests (no AWS creds needed).
