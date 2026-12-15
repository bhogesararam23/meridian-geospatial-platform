# Language migration ledger

**Purpose:** Track component-level language migrations. Rows are facts about intent and status — not aspirational duplicates of the roadmap.

**Promotion / sunset:** Binding dispositions (`promote` | `keep-opt-in` | `sunset`) live in [NATIVE_KERNEL_DISPOSITION.md](NATIVE_KERNEL_DISPOSITION.md) per [ADR-0019](../../decisions/adr/ADR-0019-native-kernel-promotion-policy.md). The product image excludes native kernels until a row is `promote`.

Legend: `proposed` | `approved` | `in_progress` | `parity` | `done` | `rejected`.

| Component | Current lang | Proposed lang | Evidence / rationale | Baseline | Status | Parity | Rollback | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Routing package publish/load | Python | Python (retain) | Content-addressed store path; not a language migration | Delaware publish 29.9 s, 15.5 MiB gzip | **done** (artifact path) | load+route OK | delete `stats.package` key; rows remain | Key `routing/graph/93074ba3…` |
| Haversine distance kernel | Python (`rank._haversine_m`) | Rust (`native/rust/meridian-geo`) | In-process ~40× rps (500k pairs); CLI parity δ≤1e-6; ranking share high but absolute 2.9 ms / 5k | see haversine_py_vs_rust + rank_haversine_share JSON | **retain Python** (FFI deferred) | keep Python | Absolute ranking cost too small to justify FFI; revisit if N≫5k or p99 regresses |
| Node Dijkstra (distance) | Python heapq reference | Rust Digraph | 40k-node grid ~23× vs Python heapq | parity + bench JSON | **parity** | keep Python | Node-to-node only; not full edge-fraction A* |
| ALT landmarks (DE) | — | Rust AltTable + A* | DE settled **0.16×** uni; bi **0.95×**; cost equal 8/8 | de_alt_mrgbin JSON | **research** | keep uni default | Grid previously hid ALT win; road topology differs |
| Edge-fraction ALT | Rust Dijkstra edge_route | Rust `route_objective_alt` + f-prune + MRALT01 | DE query **~0.05×** Dijkstra wall; cost equal 8/8; sidecar load + autodiscover | de_edge_alt_mrgbin JSON; bridge tests; local DE mralt parity | **research** (opt-in wire) | keep Dijkstra default | Auto-loads `graph.mralt`; preprocess skippable; catalogue generation_id fixed |
| Bidirectional Dijkstra | — | Rust Digraph | Cost parity vs uni on synthetic directed graphs | cargo `bidirectional_*` | **research** | keep uni | Path reconstruct via meeting node |
| Contraction Hierarchies | Python `ch_research` | Rust `ch` + `ch-parity` CLI | Witness CH path/triangle parity; native↔Python equal | `test_ch_*` + cargo `ch::` | **research** (parity) | omit CH | Not production; not wired into router; no CRP |
| ALT landmarks + A* | — | Rust `alt` | Admissible bound; grid cost parity vs Dijkstra | cargo `alt::*` | **research** | omit ALT | Not DE-benched; not production-wired |
| Offline shortest-path hot loop | Python | Rust mrgbin keep-alive | DE Δ0; warm ~4.5x; OfflineRoutingService opt-in wire | test_offline_rust_optin | **parity** (opt-in) | unset env flags | `MERIDIAN_RUST_ROUTER`+`MERIDIAN_MRGBIN`; HTTP gateway not switched |
| MVT partition encode | Python (`mapbox_vector_tile`) | Rust (`mvt` 0.10 + encode-mvt-layers) | Throughput ~227x; multi-layer dual-run structural parity (flip + y_coord_down) | golden + mvt_partition_dual_run JSON | **research** (dual-run harness) | keep Python encode | Cross-lang bytes NOT identical; Python spool path now key-order canonical (1.3) |
| Place-name normalize | Python (`match.engine`) | Rust `normalize_name` | Parity on fixture strings | test_normalize_name_parity | **parity** (CLI) | keep Python | Match hot-path FFI deferred |
| Coverage aggregation | Python/SQL | SQL retain | cells + `append_points` incremental upsert | test_coverage_* | **retain** (+append) | — | Postgres-bound; no Rust until profiled |
| Archive SHA-256 helper | Python hashlib | Go `meridian-hash` | Streaming digest parity | Python↔Go parity OK | **parity** | keep Python | Used by meridian-acquire |
| Acquisition local-file publish | Python ArchiveStore | Go `meridian-acquire` | Same `blobs/sha256/<hh>/<rest>` layout | parity test OK | **parity** (file tickets) | Python acquire | HTTPS GET added; policy still Python |
| Acquisition workers | Python | Go | Process fan-out / deploy | Worker NDJSON + metrics + idempo + rate + drain-reject + rate_limited + zip list + **job_protocol 0.1.22** (`meridian-job-v1`); Python `AcquireScheduler` + ticket-file loop + scheduled_go + summarize_run_metrics | **in_progress** | Python acquire | `MERIDIAN_ACQUIRE_USE_GO`; policy still Python; rate/leases co-located only; no message bus |
| Edge-fraction routing facade | Rust CLI | Rust `engine` | Integrate EdgeGraph into spatial engine API | cargo `engine::route_edge_fraction*` | **parity** (lib) | keep CLI | Prefer engine over one-CLI-per-kernel |
| Unified spatial engine surface | Rust kernels | Rust `engine` + `engine-batch` + `ENGINE_SURFACE.md` | Campaign 03 facade inventory; no SIMD/C++ without evidence | `native_surface` unit + cargo engine | **in_progress** | keep per-kernel CLIs | Python `meridian.native_surface` documents groups; CH/terrain research flagged |
| Geometry validation batch | Rust `validate_ring` | Python plan → Rust exec | Plan-only batch framing; no invent validity | `native_geom_validate` | **in_progress** | keep Shapely validate | Execution optional via native_batch_plan |
| Coord transform inventory | Rust webmerc | Python plan | XYZ retained; no PROJ/H3 | `native_coord_transform` | **research** | keep Python/SQL tile math | Do not replace XYZ |
| SIMD / C++ selective rewrite | Rust | SIMD intrinsics / C++ | Fashion-driven rewrite risk | `native_simd_eval` + `native_accel_compose` | **rejected** (without measured refs) | keep Rust scalar | `simd_adopted`/`cxx_scaffold` stay false; FFI overhead counted for C++ |
| Client WASM / WebGPU | TypeScript WebGL2 | Rust WASM / WebGPU | Unmeasured rewrite risk | `wasm_offline_compose` / `webgpu_eval` | **rejected** (without measured benefit) | keep WebGL2 | scaffold/rewrite stay false |
| Gateway rate-limit counter | Python+PG | Python+PG reserve batches | Optional `MERIDIAN_RATELIMIT_RESERVE` claims K per upsert; default 1 | single-process ~9×; 4 workers reserve=8 allowed==limit | **parity** (flag still default 1) | set reserve=1 | Multi-worker JSON under benchmarks/results/ |
| Renderer geometry prep | TypeScript | Rust WASM | Unprofiled | — | proposed | — | TS path | Optional |
| Canonical / workflow / policy | Python | Python | Orchestration fit | — | **retain** | — | — | No migration |
| WebGL2 renderer shell | TypeScript | TypeScript | Ships today | — | **retain** | — | — | No migration |
| PostGIS spatial SQL | SQL | SQL | Authoritative spatial DB | — | **retain** | — | — | No replacement |
| Graph connectivity QC | — | Rust (`graph-connectivity`) | DE: 36 components, largest ~99.93% | de_graph_connectivity JSON | **parity** (CLI) | — | Undirected union-find; CI tiny fixture |
| Graph SCC (oneway QC) | — | Rust Tarjan iterative + `--directed` | Tiny oneway chain parity; DE SCC≡undirected | de_graph_scc + graph_scc_parity JSON | **parity** (CLI) | — | Stack-safe iterative Tarjan |
| Graph degree QC | — | Rust `graph-degrees` | Tiny oneway parity; DE arcs=2×edges | de_graph_degrees JSON | **parity** (CLI) | — | DE package currently all bidirectional |
| Corridor AABB (GC densify) | — | Rust + bboxutil | Constant-lat chord poleward bulge | test_corridor_aabb_parity | **research** | — | Route viz / snap corridor helper |
| Turn-restriction encode | Python package JSON | Rust bearing-aware + sidecar | Absolute when no coords; bearing `turn_kind` with `--nodes` | unit + test_bearing_parity | **parity** (opt-in sidecars) | omit `--nodes`/`--restrictions` | Positive delta → right (Python); export_mrgbin emits `.nodes.json` |
| Raster NDVI kernel | Python/numpy | Rust `ndvi` | ~48 → ~302 Mpix/s synthetic | ndvi_py_vs_rust JSON | **research** | keep numpy | No FFI into COG path yet |
| Web Mercator tile_xy | Python (`coverage`) | Rust `webmerc::tile_xy` | CLI parity vs coverage clamp math | test_webmerc_tile_parity | **parity** (CLI) | keep Python/SQL | Useful for offline cell math; SQL still authoritative for builds |
| Polyline RDP simplify | Shapely/GEOS | Rust `simplify_rdp` | out_len match; Rust **0.74×** Shapely @50k×20 | simplify_rdp_py_vs_rust JSON | **retain Shapely** | keep Shapely | GEOS wins; Rust for WASM/offline without GEOS only |
| Refresh → coverage | — | Python stage | Opt-in `update_coverage` after reconcile | test_freshness_snapshots | **done** (workflow) | omit flag | `build_staged` or `append_points` |
| Geohash encode/decode | — | Rust research | Wikipedia vector `u4pruydqqvj`; does **not** replace hybrid IDs / XYZ cells | test_geohash_parity | **research** | — | Hierarchical ID experiment only |
| AABB polyline clip / bbox filter | Shapely / Python | Rust CLI | Shapely parity for open lines; inclusive point filter | test_clip_* / test_filter_bbox_* | **research** | keep Shapely tile clip | Production `clip_to_tile` remains Shapely |
| Terrain Horn slope/aspect/hillshade | Python/numpy | Rust terrain_* | Ramp fixture parity; finite elevations only | test_terrain_slope_parity | **research** | keep numpy COG path | No FFI into `terrain_derivative` yet |
| Spherical destination / midpoint | Python (`bboxutil` + geocode) | Rust destination/midpoint | CLI parity; radius_bbox analytic AABB | test_destination_parity / midpoint / NearbyBoxes | **parity** (CLI) + **done** (search helper) | keep Python | `_nearby_boxes` uses radius_bbox; Rust for offline/WASM |
| Even-odd / winding PIP | — | Rust `point_in_ring` (+ winding) | Half-open even-odd; winding agrees on simple rings | test_point_in_ring_parity | **research** | — | Holes land via `point_in_polygon`; self-intersecting differ |
| PIP boundary class | — | Rust `point_on_ring_edge` / `point_in_polygon_class` | Mid-edge + classify CLI | test_point_on_edge_parity | **research** | — | Planar eps; not wired into services |
| Coverage cell aggregate | Python Counter / SQL | Rust `webmerc_aggregate_cells` | Parity + CLI; 50k pts Python in-process faster than Rust CLI spawn | aggregate_cells_py_vs_rust JSON | **research** | keep SQL/`append_points` | FFI only if offline batch profiles demand |
| Archive CAS verify / list / stat / inventory | Python ArchiveStore | Go verify/list/stat | Re-hash + inventory + fast stat (**0.1.6**); Python `inventory`/`stat` | test_acquire_go_worker + test_archive_* | **parity** (opt-in) | Python verify | Worker integrity / CAS inventory |
| Offline snap planar vs sphere | planar equirect | Rust closest-on-segment | DE Δ≈6 m; lat65 Δ≈99 m; polar75 Δ≈253 m | snap_planar_vs_sphere JSON | **research** | keep planar offline | Do not replace OfflineRoutingService on mid-lat Δ alone |
| Raster bilinear resample | GDAL/rasterio | Rust `resample_bilinear` | Sample-centre bilinear; NaN poison | test_resample_bilinear_parity | **research** | keep GDAL COG | No FFI into `cog.window_for_bounds` yet |
| Raster grid stats | numpy | Rust `finite_minmax_mean` | Skip non-finite; null↔NaN in CLI | test_grid_stats_parity | **research** | keep numpy | Window summary research |
| Polyline geodesic length | Python `network.path_length_m` | Rust `polyline_length_*` | Dual Earth R; `--routing` flag | test_polyline_length_parity | **parity** (CLI) | keep Python | Search R vs routing R documented; unify needs ADR |
| Proximity AABB | Python planar 111km | Python+Rust analytic `radius_bbox` | Polar/high-lat containment fixed | NearbyBoxesTest + parity | **done** (search) + **parity** (CLI) | old planar helper removed | Wired into `_nearby_boxes` |
| Rhumb destination/bearing/distance | — | Rust + Python bboxutil | Loxodrome parity; GC shorter mid-lat E-W | test_rhumb_parity | **research** | — | Not for routing costs |
| Archive CAS inventory | Python ArchiveStore.inventory | Go inventory_blobs **0.1.7** | Ledger↔disk without re-hash | test_archive_inventory | **parity** (opt-in) | Python inventory | Dirty report ok=false is success |
| Cross/along-track | planar offline snap | Rust `cross_track_m` | Sphere XT/AT + signed AT + segment closest | test_cross_track_parity | **research** | keep planar offline snap | Map-match QC; atan2 AT; no OfflineRoutingService wire |
| Geodesic interpolate | — | Rust + Python bboxutil | Fraction along GC; midpoint @0.5 | test_interpolate_geodesic_parity | **research** | — | densify / route viz helper |
| Rhumb densify | — | Rust + Python bboxutil | Loxodrome step cap | test_densify_rhumb_parity | **research** | — | Companion to densify_geodesic |
| Haversine radius filter | — | Rust + Python bboxutil | Indices within radius_m | test_filter_radius_parity | **research** | — | Search prefilter research |
| Archive CAS has | Python ArchiveStore.has | Go has_blob **0.1.9** | Existence without re-hash | test_archive_has_blob | **parity** (opt-in) | Python has | Missing ⇒ exists:false |
| Archive purge_tmp | Python ArchiveStore.purge_tmp | Go purge_tmp **0.1.10** | Remove `.tmp-` leftovers only | test_archive_purge_tmp | **parity** (opt-in) | Python purge | dry_run supported |
| Sphere vs ellipsoid distance | haversine R=6371e3 | Vincenty WGS84 (research) | Rel err ~0.1–0.4% regional; ~15 km TX | haversine_vs_vincenty JSON | **research** | keep haversine ranking | ADR-0017 option D deferred |
| Final / initial bearing | Python routing._bearing | Rust + bboxutil | Arrival + initial GC bearings | test_final_bearing_parity | **research** | keep routing._bearing | densify/track helpers |
| Geodesic midpoint | inline test helpers | Rust + bboxutil | Half-haversine midpoint | test_midpoint_parity | **parity** (CLI) | — | = interpolate @0.5 |
| Polyline length (search R) | inline / network | Rust + bboxutil | Dual-R CLI; search helper | test_polyline_length_parity | **parity** (CLI) | keep network.path_length_m | ADR-0017 dual R |
| Point AABB / radius filters | inline tests | Rust + bboxutil | Inclusive AABB + haversine radius; optional bbox prefilter ~16× @50k | test_filter_*_parity | **research** | — | `prefilter=True`; PostGIS ST_DWithin remains product path |
| Lon normalize | ad-hoc wrap | Rust + bboxutil `normalize_lon` | fmod parity (−180 preserved) | test_bboxutil | **parity** (CLI) | — | Do not use Python `%` |
| Doc bbox overlap | Python `overlaps_any` | Rust `overlaps_any` + `Aabb::intersects` | Inclusive AABB–AABB; antimeridian via split boxes | test_overlaps_any_parity | **parity** (CLI) | keep Python | Search retrieve prefilter research |
| CAS ops smoke | — | Python script (+ optional Go has) | put/has/stat/list/purge on temp archive | scripts/cas_ops_smoke.py | **done** (ops) | — | Does not touch production archives |
| Rate-limit reserve trial | Python+PG | Python checklist + bench wrapper | Dry-check snapshot; optional test-DB workers | scripts/ratelimit_reserve_trial.py | **done** (ops) | reserve=1 | Production default unchanged |
| Directionality model | Python engine ad-hoc | Python `directionality` | unknown≠no; package meta completeness | test_directionality | **done** | — | MRGBIN01 still collapses no/unknown |
| CAS unreferenced GC | — | Python ArchiveStore.gc_unreferenced | dry-run default; protect + min-age | test_archive_gc | **done** (ops) | dry-run | Never deletes ledger refs |
| MRGBIN CAS publish | local file | ObjectStore `routing/mrgbin` | put_file + verify_record | test_mrgbin_publish | **parity** | — | Optional `--publish` on export_mrgbin |
| Rust engine facade | CLI-per-kernel | `meridian_geo::engine` | Batch distances / densify+bbox / filters | cargo test engine | **in_progress** | — | Prefer facade over new CLIs |

## Rejected / blocked

| Item | Reason |
| --- | --- |
| Root software licence choice | Blocked on copyright holders (`docs/licensing/SOFTWARE.md`) |
| In-process rate-limit cache | Rejected — under-counts across workers (ADR-0015) |
| Activate spool tileset | Blocked — spool13 vs pre-1.3 active: 459 byte ≠, 0 decode ≠; need 1.3 serving rebuild or owner decoded-swap approval |

