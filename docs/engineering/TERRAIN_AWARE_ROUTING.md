# Terrain-aware routing — research note

**Status:** research helpers only (not production default).  
**Module:** `meridian.routing.terrain`.

## Intent

Allow routing costs to incorporate elevation when a **lawful, admitted**
DEM (or precomputed grade) is available for an edge. Meridian must not
invent grades from missing data or treat unknown elevation as flat.

## API

- `grade_from_elevations(length_m, z0, z1)` — rise/run.
- `slope_multiplier(grade, …)` — positive Dijkstra-safe multiplier.
- `multipliers_from_edge_grades` / `apply_terrain_multipliers`.
- `summarize_terrain_coverage` — honest missing-data report.

## Non-goals

- Sampling production COGs inside the offline router by default.
- Inventing bridge/tunnel grade separation (TIGER lacks z-level).
- Replacing GDAL/Rasterio DEM pipelines with synthetic Rust kernels.
- Enabling terrain costs without an admitted elevation source.

## Next

1. Inventory admitted DEM assets that overlap routing generations.
2. Batch edge midpoint sampling into a sidecar grade table.
3. Differential tests: flat multipliers == base Dijkstra.
