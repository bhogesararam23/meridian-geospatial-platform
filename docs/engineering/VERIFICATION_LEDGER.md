# Verification ledger

| Date | Command | Result | Commit context |
| --- | --- | --- | --- |
| 2026-12-14 | Campaign 04 start checkpoint: `git rev-parse HEAD` == `origin/main` == `74180af`; CI canonical/provider/registry/docs **success** on that SHA; `meridian/**/*.py` count 356 / ~52.6k LOC | OK | GEO-0014 Phase 00 |
| 2026-12-13 | Campaign 03 **300-commit** milestone; shard/multires/traffic/CH/search/native/ops/tile/raster compose units | OK | `5318f53` / `4bdfec5..HEAD` |
| 2026-12-13 | Campaign 03 **280-commit** milestone; reproject_benchmark / webgpu_eval / access_completeness | OK | `e246f7b` / `4bdfec5..HEAD` |
| 2026-12-13 | Campaign 03 **270-commit** milestone; locality schedule / directionality / fingerprint / TLS+PITR drills | OK | `b6c5714` / `4bdfec5..HEAD` |
| 2026-12-13 | Campaign 03 **260-commit** milestone; terrain_mosaic_plan | OK | `4f9f055` / `4bdfec5..HEAD` |
| 2026-12-13 | Canonical CI continuum (post-230); known fixes: `ca859e2` (failure-drill fixture), `575f6d5` (COG path gate) | **success** majority | `4a6437e`…`0ef197b` |
| 2026-12-13 | Unit: mobile_adoption / retry_budget_compose / native_spatial_filter / content_addressed_verify / admin_hierarchy_eval | OK | Campaign 03 ~258 `bd73c9a` |
| 2026-12-13 | Campaign 03 **250-commit** milestone; cross_region_query / local_test_env / road_class / distributed_observability | OK | `206fd70` / `4bdfec5..HEAD` |
| 2026-12-13 | Unit: entity_resolve_eval / checkpoint_scheduler / incremental_regional | OK | Campaign 03 ~245 `3d63f15` |
| 2026-12-13 | Campaign 03 **240-commit** milestone; cas_replication_gate / cog_catalogue | OK | `575f6d5` / `4bdfec5..HEAD` |
| 2026-12-13 | Unit: multilingual_eval / deterministic_publish / failure_injection_drill / sdk_smoke_matrix | OK | Campaign 03 ~237 `2c37549` |
| 2026-12-13 | Canonical CI discovery-log / continuum | **success** | `f519e5a`+ (confirm HEAD; `446f469` fixture fixed in `ca859e2`) |
| 2026-12-13 | Campaign 03 **230-commit** milestone; hierarchical_bakeoff / parallel_schedule / offline_cache_compose | OK | `17e6ad3` / `4bdfec5..HEAD` |
| 2026-12-13 | Canonical CI HTTP Range verify continuum | **success** | `acc6ca6`+ (confirm HEAD) |
| 2026-12-13 | Unit: worker_recovery / landmark_route / geographic_query / query_cache_federation / windowed_pipeline / fixture_pack / storage_recovery_drill / incremental_locality | OK | Campaign 03 ~227 `4e7344a` |
| 2026-12-13 | Canonical CI desktop adoption / native geom+coord / search index continuum | **success** | `89707a7`+ (confirm HEAD) |
| 2026-12-13 | Unit: distributed_schedule (+integration) / soft_mode_publish / turn_restriction / graph_partition / geom_validate / coord_transform / index_generation / desktop_adoption / http_range_verify / admin_federation / artifact_replication | OK | Campaign 03 ~217 `440d0f2` |
| 2026-12-13 | Canonical CI usage dashboard / cross-region / migration-rollback×DR continuum | **success** | `f34f337`+ (confirm HEAD) |
| 2026-12-13 | Campaign 03 **200-commit** milestone pin; Canonical greens lease/WASM/offline/checkpoint | **success** continuum | \1783dc5\ / \4bdfec5..HEAD\ |

| 2026-12-13 | Canonical CI lease recovery / offline publish / WASM / ~184 pin / checkpoint×lease; unit temporal_catalogue | **success** / OK | Campaign 03 ~188 |

| 2026-12-13 | Unit: native_parallel / entity_federation / vector_tile_jobs / api_contract; Canonical success 6841b3c/db0ef9e/3143e74 | OK / success | Campaign 03 ~175 |

| 2026-12-13 | Unit: query_cache_metrics / integrity_sample / ch_publish / worker_obs / vegetation; Canonical success 78a5a70+ | OK / success | Campaign 03 ~163 |

| 2026-12-13 | Unit: hierarchical / backpressure / cancel / autocomplete / native_batch / multires; Canonical success 65c6a5a/278ffd3 | OK / success | Campaign 03 ~150 |

| 2026-12-13 | Unit: spatial_shard / dlq_plan / auth / rollback / multimodal / reverse_plan / SDK auth; node --test 23 | OK | Campaign 03 ~140 |

| 2026-12-13 | Canonical CI TLS / backup / deterministic archives / traffic / ~124 journal | **success** | Campaign 03 ~128 |
| 2026-12-13 | Canonical CI `935600f` CAS tile keys / landmark / spatial index / failure drill / ~100 pin | **success** | Campaign 03 ~106+ |
| 2026-12-13 | Canonical CI multilingual / TS apiVersion / research log / state pins | **success** | Campaign 03 continuum (~80) |
| 2026-12-13 | Unit: locality/checkpoint/search*/tile*/raster*/client*/sdk/ops DR/native_surface | OK | Campaign 03 wave 5+ |
| 2026-12-13 | `node --test` sdks/typescript (22) incl. api version | OK | TS SDK negotiate |
| 2026-12-13 | Canonical CI `5ad932c` / `539d169` / query_cache / http_range / reverse_eval | **success** | Campaign 03 wave |
| 2026-12-13 | Canonical CI `d401012` failure_inject | **success** | job retry/DLQ harness |
| 2026-12-13 | `tests.test_acquire_multi_worker_integration` | 1 OK | registry+bridge+scheduler |
| 2026-12-13 | Canonical CI `007ed9f` | **success** | Campaign 03 job protocol / engine pin |
| 2026-12-13 | Native Go / Native Geo CI `007ed9f` | **success** | 0.1.22 + engine facade |
| 2026-12-13 | `tests.test_tile_metadata_validate` + autocomplete + replication + raster region_jobs + job_bridge | OK | Campaign 03 wave 4 |
| 2026-12-13 | `cargo test --lib engine::` | 8 OK | engine ring/PIP/tile/graph facade |
| 2026-12-13 | `go test ./...` meridian-acquire **0.1.22** | OK | job_protocol ParseJobTicket |
| 2026-12-13 | `tests.test_geo_compute_incremental` + cross_region + job_protocol + region_encode_plan | OK | Campaign 03 wave 2–3 |
| 2026-12-13 | `tests.test_geo_compute_region_plan` + CLI plan-regions | 4 OK + CLI ok | Campaign 03 XYZ partitions |
| 2026-12-13 | `tests.test_acquire_worker_registry` + CLI | 2 OK + CLI ok | Campaign 03 worker registry |
| 2026-12-13 | `tests.test_search_relevance_eval` + CLI | 2 OK + CLI ok | Campaign 03 relevance fixtures |
| 2026-12-13 | Canonical CI `4bdfec5` | **success** | pre-C03 pin (route-verify/NBR) |
| 2026-12-13 | Canonical CI `7bf1c1a` / `1ac43e4` | **success** | route-verify suites + NBR test |
| 2026-12-13 | `engine-batch` op `ch_research` (4-node line) | OK cost=3.0 research_only | release binary smoke |
| 2026-12-13 | `cargo test --lib ch:: --release` + release build | 2/2 OK | toy CH path/triangle parity |
| 2026-12-13 | `cargo build --release` + `dijkstra` bi/alt smoke | OK cost=3.0 both | release meridian-geo |
| 2026-12-13 | Canonical CI `d25c29f` | **success** | edge-fraction engine + map-match jumps |
| 2026-12-13 | Renderer CI `e418732` | **success** | prefetch covering plan |
| 2026-12-13 | Native Geo CI `d25c29f` | **success** | engine route_edge_fraction |
| 2026-12-13 | `go test ./...` meridian-acquire 0.1.21 | OK | rate_limited metric |
| 2026-12-13 | `node --test` mercator+tile_cache | 20 pass | prefetch + fingerprint |
| 2026-12-13 | Native Go CI `aaa2245` (0.1.20) | **success** | drain reject cancelled |
| 2026-12-13 | Canonical CI `f00deee` / `5d0aa41` / `fed2c3d` | **success** | state pin / structure QC |
| 2026-12-13 | `node --test renderer/test/tile_cache.test.mjs` | 10 pass | fingerprintDecodedTile |
| 2026-12-13 | `tests.test_archive_stream_verify` prefix | 2 OK | truncated upload detect |
| 2026-12-13 | `go test ./...` meridian-acquire 0.1.20 | OK | drain reject cancelled |
| 2026-12-13 | `tests.test_raster_stats_plan` + metadata_qc | OK | stats QC gate |
| 2026-12-13 | `tests.test_package_verify_structure` | 2 OK | package structure QC |
| 2026-12-13 | `tests.test_oneway_differential` | 3 OK | directional differential |
| 2026-12-13 | `node --test renderer/test/tile_cache.test.mjs` | 9 pass | tile window invalidate |
| 2026-12-13 | `tests.test_routing_catalogue` rehash | 9 OK | catalogue-verify --rehash |
| 2026-12-13 | Canonical CI `56fa8b7` / `1c8bce2` / `a26d7d5` | **success** | renderer/acquire/raster chain |
| 2026-12-13 | Canonical CI `8fd7934` / `d97b221` / `ecad708` | **success** | reserve summarize / soft-mode rights |
| 2026-12-13 | `tests.test_cli_catalogue_verify` + orphans | 2 OK | catalogue-verify --orphans |
| 2026-12-13 | `tests.test_reserve_analysis` | 7 OK | summarize_trial + CLI |
| 2026-12-13 | `tests.test_time_dependent` | 5 OK | feed formats + multimodal guard |
| 2026-12-13 | `tests.test_acquire_scheduler` + `test_acquire_worker_loop` | 8 OK | bounded scheduler + ticket loop |
| 2026-12-13 | `tests.test_archive_retention` + `test_second_source_eval` | 10 OK | retention + NTD/NTAD quarantine |
| 2026-12-13 | `tests.test_spatial_subscriptions` | 3 OK | change-diff interest match |
| 2026-12-13 | `benchmarks/ch_native_parity.py` | ok cross_lang_equal | lab registry entry |
| 2026-12-13 | Canonical CI `d5cea67` | **success** | post-~236 pin |
| 2026-12-13 | Native Go CI `e92c61a` | **success** | scheduler path triggers |
| 2026-12-13 | `cargo test --lib ch::` + `tests.test_ch_native_parity` | 2+4 OK | Rust CH research parity |
| 2026-12-13 | Native Go CI `3e22a69` (0.1.19) | **success** | `list_zip_members` |
| 2026-12-13 | Canonical CI `c0e1abf` / `349da4e` | **success** | alternatives QC / coverage change |
| 2026-12-13 | `go test ./...` meridian-acquire | OK | zip members + prior suites |
| 2026-12-13 | `node --test test/tile_cache.test.mjs` | 7 pass | zoom-band invalidate |
| 2026-12-13 | `tests.test_ops_recovery_evidence` + leases heartbeat | OK | evidence gates |
| 2026-12-13 | `tests.test_cli_catalogue_verify` | OK | archive catalogue-verify |
| 2026-12-13 | `python -m unittest tests.test_gateway_touch tests.test_coverage_attribution tests.test_release_bounded tests.test_tile_spool tests.test_release_stream` | 10 tests, OK | before `bde192e` |
| 2026-12-13 | `python scripts/check_docs.py` | 0 errors, warnings only | `bde192e` |
| 2026-12-13 | `python scripts/registry_check.py` | 0 errors, 0 warnings, 24 datasets | this OSM registry change |
| 2026-12-13 | `python -m unittest tests.test_registry.RegistryCase.test_osm_without_evaluation_only_is_rejected tests.test_registry.RegistryCase.test_valid_evaluation_only_osm tests.test_registry.RegistryCase.test_valid_candidate_quarantined_rejected_deprecated` | 3 tests, OK | this OSM registry change |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_coverage_cells` | 8 tests, OK. Pilot `meridian` still 51246 entities | after the column-index fix |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_storage.LocalStoreTest.test_get_key_roundtrip tests.test_routing_package.PackageExportDbTest.test_publish_records_content_addressed_key` | 2 tests, OK | routing package publish |
| 2026-12-13 | Publish + offline route Delaware `8bfb4d19-…` via `package.publish` / `OfflineRoutingService.from_generation` | publish 29.9 s, 15495435 bytes, key `routing/graph/93074ba3…`; load 11.5 s; route distance_m 84551 in 3.6 s | local store under `data/artifacts` (not Git) |
| 2026-12-13 | `cargo test --manifest-path native/rust/meridian-geo/Cargo.toml` | 3 tests OK | rustc 1.100.1 |
| 2026-12-13 | `python -m unittest tests.test_meridian_geo_parity` | 2 tests OK (δ≤1e-6) | release `meridian-geo` binary |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_ratelimit_reserve tests.test_gateway.RateLimitTests` | 6 tests OK | reserve default remains 1 |
| 2026-12-13 | Online vs offline DE route (Wilmington→Dover coords) | online warm 3.55 s / 84564.6 m; offline warm 2.17 s / 84551.0 m; Δ 13.6 m; load 25.8 s | `benchmarks/results/routing_online_vs_offline_de_2026-12-13.json` |
| 2026-12-13 | `python -m unittest tests.test_routing_package_stage` | 2 tests OK | opt-in package stage |
| 2026-12-13 | `MERIDIAN_RATELIMIT_RESERVE=8 python benchmarks/ratelimit_reserve_workers.py` (4 workers × 80, limit 100) | allowed=100 denied=220 db_count=100 ok_strict | `benchmarks/results/ratelimit_reserve_workers_2026-12-13.json` |
| 2026-12-13 | `go test ./...` in `native/go/meridian-hash` + `tests.test_meridian_hash_parity` | OK | Go 1.27.4 |
| 2026-12-13 | Haversine 500k in-process | Python 0.531 s (0.94M rps); Rust release 0.013 s (38.3M rps); ~40× | `benchmarks/results/haversine_py_vs_rust_2026-12-13.json` |
| 2026-12-13 | Dijkstra grid side=200 | Python 0.106 s; Rust 0.0045 s; cost 398 both; ~23× | `benchmarks/results/dijkstra_grid_py_vs_rust_2026-12-13.json` |
| 2026-12-13 | `python benchmarks/mvt_encode_baseline.py` | 11.7 encodes/s, 200 features, mean 8250 B | `benchmarks/results/mvt_encode_python_baseline_2026-12-13.json` |
| 2026-12-13 | `python -m unittest tests.test_meridian_acquire_go` | OK | Go local-file acquire |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_routing_serve_path` | 2 tests OK | package serve path opt-in |
| 2026-12-13 | Snap PostGIS vs package on 5 DE points | 4 same-edge matches; max distance_delta_m 0.734; 1 both-null | `benchmarks/results/snap_postgis_vs_package_de_2026-12-13.json` |
| 2026-12-13 | Route parity matrix 6 DE OD pairs | max Δ 19.8 m; offline faster warm | `benchmarks/results/route_parity_matrix_de_2026-12-13.json` |
| 2026-12-13 | MVT golden structural compare | feature_count 5; rings_match_after_y_flip true; bytes_equal false | mvt_golden_compare |
| 2026-12-13 | `python -m unittest tests.test_acquire_go_engine tests.test_acquire_go_worker` | OK | Go engine opt-in |
| 2026-12-13 | DE edge_route local + corridor | same 40/40; two-edge 25/25; corridor 6/6 delta 0 | edge_route_parity_de*.json |
| 2026-12-13 | `python -m unittest tests.test_routing` (incl. shortest turn_penalty) | 14 OK | engine `_turn_penalty` |
| 2026-12-13 | mrgbin server bench (3 OD) | cold 0.52 s; warm 0.28 s; ~1.9x | mrgbin_server_bench_2026-12-13.json |
| 2026-12-13 | `go test` meridian-acquire (SSRF + pin) | OK | DNS-pinned dial |
| 2026-12-13 | Warm MrgbinRouter vs Python offline DE (6 OD) | mean 0.076 vs 0.344 s; Δ 0 m | `rust_router_vs_offline_de_2026-12-13.json` |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_routing_serve_path` | 2 OK | after keep-alive close |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test python -m unittest tests.test_coverage_cells tests.test_coverage_attribution` | 9 OK | SQL coverage retain |
| 2026-12-13 | Warm mrgbin N=30 | 15.8 rps, mean 0.063 s | mrgbin_server_bench_n30 |
| 2026-12-13 | `python -m unittest tests.test_offline_rust_optin` | 2 OK | OfflineRoutingService rust wire |
| 2026-12-13 | MVT partition dual-run (roads/places/water) | structural_parity true (flip + y_coord_down); bytes ≠ | `mvt_partition_dual_run_2026-12-13.json` |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test` ratelimit 8×200 r8 / r1-refund | allowed=200 db_count=200 both | `ratelimit_reserve_workers_8x200_*` |
| 2026-12-13 | `meridian-geo graph-connectivity` DE mrgbin | 36 components; largest_ppm 999272; 0 isolates | `de_graph_connectivity_2026-12-13.json` |
| 2026-12-13 | NDVI numpy vs Rust 1e6×20 | ~48.1 vs ~302.5 Mpix/s | `ndvi_py_vs_rust_2026-12-13.json` |
| 2026-12-13 | `go test` meridian-acquire (CGNAT + SSRF) | OK | 100.64/10 denied |
| 2026-12-13 | `python -m unittest tests.test_tile_encode_canonical` | OK; spool↔direct bytes equal | BUILD_VERSION 1.3 |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test` coverage cells+attr | 9 OK | SQL retain |
| 2026-12-13 | `cargo test` meridian-geo | 21+ lib tests OK | connectivity/ndvi/normalize/ring |
| 2026-12-13 | XYZ DE bbox cell counts | z7=2 z11=66 | `xyz_cell_count_de_2026-12-13.json` |
| 2026-12-13 | `go test` HTML content-type refuse | OK | meridian-acquire |
| 2026-12-13 | spool13 rebuild + twin + Range smoke | built `b33c8ed0…`; twin identical; local 206 PMTiles | not activated |
| 2026-12-13 | `cargo test --lib edge_route` + bearing parity | 12 + 4 OK | turn_kind side fix |
| 2026-12-13 | `go test` acquire + Python bridge ops | OK | check_url/hash_file |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test` append_points | OK | incremental coverage |
| 2026-12-13 | DE corridor edge_route parity (6 pairs) | max_delta_m 0, pass | after nodes sidecar |
| 2026-12-13 | `tests.test_offline_rust_optin` | OK; nodes_lonlat true | with `.nodes.json` |
| 2026-12-13 | `scripts/verify_native_cli.py` | ok (geo + acquire ops) | acquire lists ops |
| 2026-12-13 | `scripts/check_docs.py` | 0 errors, 14 warnings | LICENSE gap intentional |
| 2026-12-13 | `cargo test --lib` meridian-geo | 35 OK | +simplify +webmerc |
| 2026-12-13 | `tests.test_webmerc_tile_parity` + `test_simplify_rdp_parity` | OK | CLI ↔ Python/Shapely |
| 2026-12-13 | `MERIDIAN_PG_DB=meridian_test` RefreshStagesTest | 6 OK | coverage stage opt-in |
| 2026-12-13 | `scripts/verify_native_cli.py` | ok (+tile-xy +simplify-rdp) | release binary |
| 2026-12-13 | simplify RDP 50k×20 tol=0.5 | Shapely 2.19M pps; Rust 1.63M pps; out_len 5356 both; **0.74×** | `simplify_rdp_py_vs_rust_2026-12-13.json` |
| 2026-12-13 | `cargo test --lib clip::` + `test_clip_polyline_parity` | 4 + 1 OK | AABB Liang–Barsky |
| 2026-12-13 | `go test` meridian-acquire + version | OK; **0.1.2** | Range resume `partial_path` |
| 2026-12-13 | `scripts/smoke_tile_host_port.py` | health ok; tilesets=0 on deploy DB | host :8787 mapped |
| 2026-12-13 | `test_publish_https_forwards_partial_path` | OK | Python bridge |
| 2026-12-13 | geohash vs XYZ DE sample | xyz z11=72; gh p6=14673; spot_ok | retain XYZ |
| 2026-12-13 | `go test` + version 0.1.3 | OK; ops include head_url | Range + HEAD |
| 2026-12-13 | `tests.test_bboxutil` + split-bbox CLI | OK | search wrap viewbox |
| 2026-12-13 | `scripts/smoke_tile_host_port.py` | health ok; tilesets=0 | after recreate |
| 2026-12-13 | `cargo test` meridian-geo | **61** lib tests OK | destination/midpoint/PIP/resample/radius/length/track |
| 2026-12-13 | destination/midpoint/PIP/radius_bbox/polyline/cross-track parity | OK | CLI ↔ Python |
| 2026-12-13 | `NearbyBoxesTest` after analytic radius_bbox | 3 OK | reverse-geocode prefilter |
| 2026-12-13 | `go test` acquire + verify_blob bridge | OK; **0.1.4** | CAS re-hash op |
| 2026-12-13 | polyline dual-radius (search vs routing) | Δ≈0.15 m / 1° arc documented | ADR needed to unify |
| 2026-12-13 | `snap_planar_vs_sphere.py` | DE Δ≈6 m; lat65 Δ≈99 m; retain planar offline | `snap_planar_vs_sphere_2026-12-13.json` |
| 2026-12-13 | `scripts/verify_native_cli.py` | ok (+destination +radius_bbox +verify_blob) | release binaries |
| 2026-12-13 | sphere/PIP/acquire consolidated suite | 32 tests OK | destination→PIP + NearbyBoxes + Go 0.1.6 |
| 2026-12-13 | `cargo test --lib` meridian-geo | **65** OK | +grid-stats |
| 2026-12-13 | `go test` acquire 0.1.6 | OK | list_blobs + stat_blob |

| 2026-12-13 | ArchiveStore.inventory/stat + Go 0.1.7 inventory_blobs | OK | CAS ledger↔disk |
| 2026-12-13 | polar snap bench | polar75 Δ≈253 m | retain planar offline |
| 2026-12-13 | aggregate/coarsen-cells + PIP boundary + rhumb + sphere area + densify | cargo lib + parity OK | research kernels |
| 2026-12-13 | `cargo test --lib` meridian-geo | **88** OK | interpolate/signed AT/densify_rhumb/filter_radius |
| 2026-12-13 | cross-track / interpolate / densify_rhumb / filter_radius parity | OK | CLI ↔ Python |
| 2026-12-13 | `haversine_vs_vincenty.py` | max abs Δ≈15 km TX; rel ~0.1–0.4% regional | ADR-0017 option D deferred |
| 2026-12-13 | `go test` acquire + has_blob + purge_tmp | OK; **0.1.10** | CAS ops |
| 2026-12-13 | `tests.test_archive_has_blob` + `test_archive_purge_tmp` | OK | Python↔Go |
| 2026-12-13 | densify geodesic vs rhumb @25 km | equal vertex counts on sampled cases | densify_geodesic_vs_rhumb JSON |
| 2026-12-13 | bboxutil/track/filter/archive/ratelimit suite | **44** tests OK | post-compaction segment |
| 2026-12-13 | `cargo test --lib` meridian-geo | **90** OK | filter_points_in_boxes |
| 2026-12-13 | Go acquire has_blob + purge_tmp | OK; **0.1.10** | CAS ops |
| 2026-12-13 | `scripts/verify_native_cli.py` | ok (+interpolate +filter-radius +has/purge) | release binaries |
| 2026-12-13 | filter_radius prefilter @50k pts | exact 0.0525 s; prefilter 0.0032 s; **16.27×**; results equal | filter_radius_prefilter JSON |
| 2026-12-13 | Canonical CI after PG env isolation (5731a0) | **success** | port+password restore |
| 2026-12-13 | Native Geo / Registry CI (d32b398) | **success** | requirements.txt; BUILD 1.3; scoped registry |
| 2026-12-13 | python -m unittest tests.test_directionality tests.test_archive_gc tests.test_mrgbin_publish tests.test_graph_qc tests.test_pg_env_isolation | OK | Campaign 02 |
| 2026-12-13 | go test ./... meridian-acquire 0.1.11 + worker | OK | TestWorkerHasBlobConcurrent |
| 2026-12-13 | cargo test engine meridian-geo | 2 OK | engine facade |
| 2026-12-13 | `python -m unittest tests.test_gc_protect tests.test_hpms_schema` | 10 OK | GC protect + HPMS audit |
| 2026-12-13 | `cargo test bidirectional --lib` | 2 OK | bi-Dijkstra parity |
| 2026-12-13 | `cargo test alt --lib` | ALT tests OK | landmarks research |
| 2026-12-13 | `go test ./...` meridian-acquire **0.1.12** | OK | TestWorkerMetricsControl |
| 2026-12-13 | `go test ./...` meridian-acquire **0.1.13** | OK | TestWorkerIdempotencyKey |
| 2026-12-13 | `python scripts/cas_ops_smoke.py` | ok (range+audit+purge; go_has) | CAS ops |
| 2026-12-13 | Canonical CI `90397ea` / `7173da9` / `0b124f9` | **success** | Campaign 02 continuation |
| 2026-12-13 | `cargo test route_nodes_uni_bi_alt` | OK | engine facade |
| 2026-12-13 | `python benchmarks/alt_vs_dijkstra_grid.py` | side=80 cost 158 in 0.006 s | results JSON |
| 2026-12-13 | Canonical CI catalogue/TLS/PITR SHAs | **success** | Campaign 02 |
| 2026-12-13 | Native Go CI `6c63bca` (0.1.13) | **success** | idempotency |
| 2026-12-13 | `cargo test --lib` meridian-geo | **103** passed | bi-Dijkstra + ALT + engine |
| 2026-12-13 | `node renderer/bench/decode_bench.mjs` | mvt mean ~0.073 ms | renderer_decode_bench JSON |
| 2026-12-13 | `python -m unittest tests.test_tile_spool_resume` | OK | interrupt resume |
| 2026-12-13 | `meridian-geo dijkstra` modes bi/alt | cost 3 path parity | release binary |
| 2026-12-13 | `python benchmarks/alt_vs_dijkstra_rust_cli.py` | side=40 cost_parity true; CLI wall ~10 ms | results JSON |
| 2026-12-13 | Canonical digraph smoke `eb5730c` | **success** | verify_native_cli modes |
| 2026-12-13 | `python benchmarks/de_quadrant_partition.py` | border 262 / 0.078%; NE=76 | de_quadrant_partition JSON |
| 2026-12-13 | `python benchmarks/de_partition_crosscut_routes.py` | load 0.29 s; same 97 m; cross 33.7 km | crosscut JSON |
| 2026-12-13 | `bench-dijkstra --side 200 --repeats 20` modes | uni 3.0 ms; bi 7.7 ms; alt 3.8 ms | bench_dijkstra_modes JSON |
| 2026-12-13 | Native Go CI `eb2cc17` (**0.1.14**) | **success** | durable idempo-file |
| 2026-12-13 | `python -m unittest tests.test_routing_uncertainty` | OK | uncertainty states |
| 2026-12-13 | `python benchmarks/de_partition_stitch_parity.py` | equal=10 worse=0 better=0 missing=2; 26.9 s | stitch JSON |
| 2026-12-13 | `bench-alt-mrgbin` DE 8L×8 pairs | equal=8; alt/uni=0.163; bi/uni=0.947; pre~0.23 s | de_alt_mrgbin JSON |
| 2026-12-13 | `cargo test --lib` meridian-geo | 104 OK | ALT/bi settled stats |
| 2026-12-13 | `python -m unittest tests.test_acquire_leases tests.test_acquire_go_worker_batch` | OK | file leases + batch skip |
| 2026-12-13 | `python -m unittest tests.test_hpms_schema tests.test_graph_partition` | OK | orientation inventory + stitch |
| 2026-12-13 | `bench-edge-alt-mrgbin` DE 8×8 | equal 8/8; alt wall 0.89 vs dijk 0.58 | de_edge_alt_mrgbin JSON |
| 2026-12-13 | `bench-edge-alt-mrgbin` + f-prune | equal 8/8; alt **0.028** vs dijk **0.57** (~0.05×) | same JSON refreshed |
| 2026-12-13 | `cargo test --lib` meridian-geo | 105 OK | edge-fraction ALT |
| 2026-12-13 | `node --test renderer/test/tile_cache.test.mjs` | 2 pass | tile cache helpers |
| 2026-12-13 | `node renderer/bench/draw_budget_bench.mjs` | DE viewports 24/18/6 tiles | draw_budget JSON |
| 2026-12-13 | Canonical CI `53f8cc4` / `bde6c8c` | **success** | overlay + ADR-0018 |
| 2026-12-13 | Canonical CI `0e6b9ed` | **success** | lab optional native ALT entries |
| 2026-12-13 | Native Go CI `4a84417` (**0.1.15**) | **success** | rate-per-sec token bucket |
| 2026-12-13 | Native Go CI on **0.1.16** rate-table | **success** | `49119351144` |
| 2026-12-13 | Native Geo CI on MRALT01 `510fc34` | **success** | `49119759902` |
| 2026-12-13 | `python scripts/serving_rebuild_1_3_checklist.py` | dry ok; port≠55432 (env 5432 test) | no rebuild claimed |
| 2026-12-13 | Gateway `/metrics` PG budget gauges | **NOT RUN** locally (meridian_test connect hang) | code + assertion landed; CI Canonical covers |
| 2026-12-13 | `tests.test_db_budget` + connect opt-in | OK | process-local |
| 2026-12-13 | `tests.test_supply_chain_probe` | OK exit 2 dry | honesty gate |
| 2026-12-13 | `node renderer/bench/visual_fingerprint_bench.mjs` | 500 feats; hash recorded | results JSON |

| 2026-12-13 | `tests.test_mralt_publish` + Go purge incoming | OK; Go **0.1.17** | local |
| 2026-12-13 | Renderer `tile_cache` fingerprint suite | 4/4 pass | `renderer-quality` success |
| 2026-12-13 | Canonical CI `8188f88` | **success** | 1.3 rebuild checklist |
| 2026-12-13 | `python scripts/verify_native_cli.py` | ok incl. bench-edge-alt usage | local release binary |
| 2026-12-13 | Canonical CI `960f3bb`/`ff23a3a` | **failure** (lab missing meridian-geo) | fixed by optional flag |
| 2026-12-13 | `tests.test_mralt_publish` + catalogue generation_id | OK | `8ccac15` |
| 2026-12-13 | DE local MRALT01 write+publish+ALT route | cost match Dijkstra; settled 7083; load 0.16 s | evidence under `data/artifacts/` (gitignored) |
| 2026-12-13 | `tests.test_soft_mode_sources` + lease inventory + parallel_encode_bench | OK | research units |
| 2026-12-13 | `tests.test_time_dependent` + `test_gc_report` + coverage soft_mode | OK | |
| 2026-12-13 | `tests.test_reserve_analysis` multi-worker model | OK | production reserve default still 1 |
| 2026-12-13 | `node --test renderer/test/tile_cache.test.mjs` | 6/6 pass | invalidate + visibility budget |
| 2026-12-13 | Canonical CI on `8ccac15` | **success** | generation_id fix |
| 2026-12-13 | `tests.test_routing_map_match_qc` count/list | OK | `3af3728` |
| 2026-12-13 | Native Go CI **0.1.18** (`aad8a35`) | **success** | drain control |
| 2026-12-13 | Canonical CI `e04b01a` | **success** | metrics stale purge |
| 2026-12-13 | `ch_research_parity` + `parallel_encode_makespan` | OK results JSON | lab registry |
| 2026-12-13 | `archive stream-verify` CLI smoke | ok | large-file hash |
| 2026-12-13 | DE MRALT01 local ALT vs Dijkstra | cost match; settled 7083 | gitignored artifacts |
