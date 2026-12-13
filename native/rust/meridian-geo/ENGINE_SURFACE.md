# meridian-geo engine surface (Campaign 03)

Authoritative algorithms remain in their modules. The `engine` facade
groups common workflows for batch / future FFI callers.

## Facade groups (see `src/engine.rs`)

| Group | Ops | Notes |
| --- | --- | --- |
| Distance / densify | `distances_m`, `corridor_bbox`, `densify_and_bbox` | Haversine metres |
| Filters | `filter_radius`, `filter_aabb`, `filter_boxes`, `doc_overlaps`, `split_query_bbox` | Search prefilters |
| Ring / PIP | `ring_area`, `point_in_ring` / validate helpers | Engine-batch `validate_ring` |
| WebMercator | `tile_xy`, `tile_bounds_deg` | XYZ retain — not H3/S2 |
| Graph | SCC / degrees / undirected components | Connectivity QC |
| Routing research | ALT query, CH contract/query | Toy CH not production-wired |
| Terrain | slope / aspect / hillshade | Research; prefer GDAL for COG |

## CLI batch

`engine-batch` reads JSON `{ "ops": [ ... ] }` from stdin. Does not
replace individual kernel CLIs.

## Non-goals

- No SIMD adoption without measured benefit on real regional workloads.
- No C++ scaffold unless a specific kernel shows material deficit vs Rust.
- No PyO3 NDVI / haversine FFI until measured.
- Do not duplicate Shapely/GEOS simplify (RDP slower 0.74×).
