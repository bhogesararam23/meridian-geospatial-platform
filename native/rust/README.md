# Native compute (experimental)

**Status:** Opt-in research/parity kernels. Production services default to Python.

| Crate | Language | Purpose |
| --- | --- | --- |
| `meridian-geo` | Rust | Spatial/graph/raster kernels + CLI for parity and benches |

Notable commands (release binary):

- `haversine` / `haversine-batch` / `dijkstra` / `edge-route` / `edge-route-bin[-server]`
- `encode-mvt-layers` / `graph-connectivity` / `bench-*`
- `normalize-name` / `ring-area` / `flip-y`
- `tile-xy` / `simplify-rdp` / `clip-polyline` / `filter-bbox` / `bearing`
- `destination` / `midpoint` / `radius-bbox` / `polyline-length` / `cross-track`
- `point-in-ring` (planar even-odd PIP)
- `geohash-encode` / `geohash-decode` / `split-bbox` (research; XYZ coverage retained)
- `terrain-slope` / `terrain-aspect` / `terrain-hillshade` / `resample-bilinear` / `grid-stats` (research; COG stays GDAL/numpy)
- `point-in-polygon` (exterior + holes; even-odd)

Build:

```bash
cargo test --manifest-path native/rust/meridian-geo/Cargo.toml
cargo build --release --manifest-path native/rust/meridian-geo/Cargo.toml
```

CI: `.github/workflows/native-geo-quality.yml`.

See `docs/architecture/LANGUAGE_STRATEGY.md`,
`docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`, and ADR-0019 /
`docs/engineering/NATIVE_KERNEL_DISPOSITION.md` (experimental; not in product image).
