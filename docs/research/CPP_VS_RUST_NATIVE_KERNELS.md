# C++ vs Rust for Meridian native kernels

**Status:** RESEARCH / PROPOSED. No in-tree C++ yet.

## When C++ would be justified

- Need direct, first-class use of GDAL/GEOS/PROJ C++ APIs where Rust
  bindings are missing features or add measurable copy overhead.
- Existing vendor SDK is C++-only and wrapping cost exceeds rewrite.
- A written benchmark shows Rust + FFI losing a hard latency SLO that
  a careful C++/RAII kernel recovers — with ASan/TSan/UBSan in CI.

## Why Rust remains the default native choice (CURRENT research)

- `meridian-geo` already covers distance, graph, MVT demo, connectivity,
  NDVI, normalize with memory-safety defaults.
- GeoRust ecosystem covers many GEOS/GDAL needs without owning GDAL’s
  full surface area in-tree.
- Sanitizer + ownership story reduces review cost for agent-authored code.

## Decision rule

Do not add a C++ toolchain to CI until an ADR names a specific kernel,
baseline numbers, and the Rust-binding gap. Prefer calling system GDAL
via existing Python/PostGIS paths for GIS I/O.
