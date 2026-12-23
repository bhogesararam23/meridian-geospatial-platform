# Workstream status

**Updated:** 2026-12-14 (Campaign 04 / GEO-0014 started @ `74180af`). Prefer `git rev-parse HEAD`.

| Workstream | Status | Evidence |
| --- | --- | --- |
| Software licence | Blocked on copyright holders | `docs/licensing/SOFTWARE.md` |
| Dataset licence inventory | Current cards tabulated; native registry URLs | `docs/licensing/` |
| OSM isolation at registry CI | Fail closed when `evaluation_only` missing | `scripts/registry_check.py` |
| Current architecture record | Written | `docs/current/` |
| Contributor setup without the pilot | Written and unit-tested | `docs/public/GETTING_STARTED.md` |
| Search benchmark | Measured; haversine FFI deferred | `rank_haversine_share_*.json` |
| Search antimeridian + radius_bbox | Landed (`bboxutil` + retrieve/rank OR) | `tests.test_bboxutil` |
| Spool tileset | spool13 **built** (1.3); not activated | `SPOOL_BYTE_IDENTITY.md`; host :8787 health |
| Coverage incremental | `append_points` + refresh opt-in stage; Rust aggregate/coarsen/tile-bounds research | `test_freshness_snapshots`; aggregate_cells bench |
| Routing artifact | DE package + mrgbin CAS publish + undirected/SCC/degrees QC | `mrgbin_publish`; `graph_qc`; connectivity JSON |
| Directionality | Model + admission rules in graph QC; HPMS not admitted | `admission_rules`; `second_source_eval` |
| Turn restriction QC | Structural vocabulary + edge/node ref checks | `turn_qc.py`; folded into `graph_qc` |
| Archive GC | `gc_unreferenced` + protect-json + active-routing protect | `test_gc_protect`; `archive gc-protect-dump` |
| Tile spool resume | Reopen existing spool dir after interrupt | `test_tile_spool_resume` |
| Coverage intel | Overlap + feature gaps + freshness + change diffs | `coverage_intel.py`; `coverage_change.py` |
| Ops probes | TLS/PITR/supply-chain evidence gates (file-only refused) | `ops/recovery_evidence.py` |
| CI isolation | PG port+password restore; Native deps; Registry scoped | Canonical green `a5731a0` |
| Language strategy / target architecture | PROPOSED; priorities refreshed | `LANGUAGE_STRATEGY.md` |
| Rust `meridian-geo` | Kernels + engine facade + SCC/degrees; **98+** lib tests | RDP retain Shapely; XYZ retain; research-only |
| Go acquire / hash | Opt-in + worker **v0.1.21** zip list + drain-reject + rate_limited metric + CAS | `list_zip_members`; `rate_limited` |
| Graph partition | DE border 0.078%; stitch equal=10; ADR-0018 proposed; MRGOVL01 local CAS | stitch/overlay JSON; catalogue partition_set |
| Routing search algos | Node ALT 0.16×; edge ALT+f-prune **~0.05×**; offline ALT wire + **MRALT01** | `write-alt-mrgbin`; `MERIDIAN_RUST_ROUTER_ALT` |
| Acquire leases | File leases + inventory + cooperative heartbeat | `leases.run_with_heartbeat` |
| Directionality uncertainty | unknown/low/stale/disputed; coverage intel folded | `uncertainty.py`; `coverage_intel` |
| HPMS orientation inventory | Candidate fields listed; still not interpretable | `hpms_schema.inventory_orientation_fields` |
| Renderer draw budget | coveringTiles + estimateDrawBudget (no GPU yet) | `draw_budget_bench.mjs` |
| Archive GC overlays | Protect mrgovl + partition_set digests | `gc_protect.py` |
| Renderer profile | CPU MVT/PMTiles decode microbench landed | `renderer/bench/decode_bench.mjs` |
| Raster COG | Windowed reads + `plan_windows` + mosaic job planner | `mosaic_plan.py` |
| Artifact lifecycle | 15-stage MRGBIN01 checklist | `test_artifact_lifecycle` |
| Perf lab | Unified registry index | `benchmarks/lab_registry.py` |
| Archive CAS ops | Python list/inventory/stat/has/purge_tmp + CLI + `cas_ops_smoke` | `test_archive_*`; `scripts/cas_ops_smoke.py` |
| Earth radii | Dual R documented; ADR-0017 **proposed**; Vincenty evidence recorded | `ADR-0017-earth-radius-constants.md` |
| Offline snap | Planar retained; sphere XT + polar stress | polar75 Δ≈253 m; polar_diag Δ≈916 m |
| Gateway | Lifespan drain + 503 middleware; budget gauges; reservation snapshot | `test_gateway_drain*`; `/metrics` |
| Soft-mode / multimodal | Inventory + rights checklist + NTD quarantine + coverage Q&A | `rights_review_checklist`; OSM blocked |
| MRALT01 | Sidecar + CAS + catalogue lookup + graph `.mralt` autodiscover | local DE cost parity evidence |
| Time-dependent routing | Feed admission guard only (no invented GTFS) | `time_dependent.py` |
| Archive GC reports | Human-readable dry-run/delete text + `--text-report` | `gc_report.py` |
| Tile parallel encode | Makespan research bench (production sequential) | `parallel_encode_bench.py` |
| Acquire leases | Inventory live/expired without delete | `leases.inventory` |
| Map-match API | `matches` rows + `qc` summary on responses | `service.map_match` |
| Go acquire | **0.1.21** drain reject + rate_limited metrics | Native Go on `561c21d`+ |
| Raster metadata QC | inspect/validate + stats_plan gate | `metadata_qc.py`; `inspect_with_qc` |
| Package structure QC | integrity + edge/turn/directionality | `package.verify_structure` |
| Catalogue content rehash | `--rehash` sample via verify_blobs | `verify_catalogue_content` |
| Routing verification | turn/oneway/disconnected/map_match + sparse fixtures | `route-verify`; `sparse_fixtures` |
| Spatial structure gaps | package structure → subscription match | `match_structure_gap`; CLI |
| Renderer prefetch | coveringTiles margin + cache miss diff | `prefetchCoveringTiles`; `prefetchMisses` |
| CAS interrupted puts | incoming staleness + integrity fold-in | `incoming_staleness_report` |
| Extract planning | resume_plan + bounded batch | `extract_plan.py` |
| CAS prefix verify | truncated upload detection | `stream-verify --prefix-length` |
| Renderer visual FP | fingerprintDecodedTile + lab bench | `tile_cache.js`; decode/visual benches |
| CH research | Python+Rust parity + engine-batch; not router-wired | `ch.rs`; `test_ch_native_parity` |
| Spatial subscriptions | Bbox interest overlap (no bus) | `spatial_subscriptions.py` |
| Offline nav readiness | mrgbin+mrgpkg checklist | `offline_nav.py` |
| SDKs | Python/TS health drain + map-match QC helpers | `sdks/` |
| Rate-limit hygiene | Stale reservation purge + metrics gauge | `purge_stale_reservations` |
| Stream verify | Chunked SHA-256 CLI | `archive stream-verify` |
| Supply-chain honesty | Probe refuses lockfile-only completeness | `supply_chain_probe.py` |
| DB connection budget | Opt-in `MERIDIAN_PG_BUDGET` + gauges | `db_budget.py` |
| Rate-limit reserve | Implemented; deny refunds aligned; gauges + trial + summarize_trial | Multi-worker allowed==limit; default reserve=1 |
| MVT research | Dual-run partition harness green | `MVT_DETERMINISTIC_PARITY.md` |
| Rust offline router wire | Opt-in landed (Dijkstra + ALT); HTTP not switched | `RUST_OFFLINE_ROUTER_WIRE.md` |
| Accessibility / terrain / multimodal | Research multipliers + soft-mode coverage (no invented attrs) | `accessibility.py`; `terrain.py`; `multimodal.py` |
| Map-match QC | Match fraction / snap percentiles / gap runs | `map_match_qc.py` |
| Catalogue version mgmt | retire / pin_generation / audit_catalogue | `catalogue.py` |
| Renderer tile cache | TileCache LRU + geometryFingerprint | `tile_cache.js` |
| Point-in-radius prefilter | Research; ~16× @50k vs exact | `filter_radius_prefilter_*.json` |
| PITR, TLS | Evidence gates ready; live drills not run | `ops.recovery_evidence` |
| Second road source | Eval gate (TIGER/HPMS/OSM/USGS NTD/BTS NTAD); only TIGER admitted_pilot | `second_source_eval.py` |
| Renderer tile cache | LRU + zoom-band invalidate + fingerprint | `invalidateOutsideZoom` |
| Renderer residency evidence | Measured browser heap + LRU residency (mock gateway, synthetic fixture; cap 300 observed enforced) | `e2e/measure_residency.mjs`; `benchmarks/RESULTS_RENDERER_RESIDENCY.md` |
| Acquire scheduler | Bounded inflight + leases + idempo + drain + ticket-file loop | `scheduler.py`; `worker_loop.py` |
| CAS retention | Dry-run protect-set / grace plan CLI | `archive/retention.py` |
| Spatial subscriptions | Overlap + change-diff interest match (no bus) | `match_change_diff` |
| Perf lab | CH native parity registered | `ch_native_parity.py` |
| Geo compute partitions | XYZ plan/assign/cross-region/incremental (capped) | `geo_compute.*`; CLI `geo-compute` |
| Acquire worker registry | File heartbeats + TTL purge (no message bus) | `worker_registry.py`; CLI `worker-registry` |
| Acquire job protocol | `meridian-job-v1` retry/DLQ/cancel; Go 0.1.22 parse | `job_protocol.py`; `job_protocol.go` |
| Search relevance eval | Fixture hit@k / MRR (not live A/B) | `relevance_eval.py`; CLI `search-relevance` |
| Tile regional encode | Research shard plan + analytical makespan | `region_encode_plan.py` |
| Tile metadata QC | Structural validate; never activates | `metadata_validate.py` |
| Raster region jobs | Mosaic windows per XYZ shard | `raster/region_jobs.py` |
| CAS replication plan | Multi-site missing digest transfers | `archive/replication_plan.py` |
| Search autocomplete eval | Fixture hit@k / MRR | `autocomplete_eval.py` |
| Job bridge | meridian-job-v1 → AcquireScheduler tickets | `job_bridge.py` |
| Rust engine facade | Ring/PIP/tile/graph/terrain over existing kernels | `engine.rs` |
| Access inventory | unknown≠no; folded into graph_qc | `access_inventory.py` |
| Speed profiles | Inventory without invented defaults; graph_qc | `speed_profile_inventory.py` |
| Soft-mode gate | Never production_ready; folded into graph_qc | `soft_mode_gate.py` |
| Multi-worker acquire | Registry + job_bridge + scheduler integration | `test_acquire_multi_worker_integration` |
| HTTP Range / CDN | Byte-range + immutable header plans | `http_range_plan.py` |
| SDK eval fixtures | Python + TypeScript offline cases | `meridian_client.fixtures`; `fixtures.ts` |
| Search QueryCache | Opt-in TTL for autocomplete + /v1/search | `MERIDIAN_SEARCH_QUERY_CACHE_TTL` |
| CAS replication verify | Local presence check (no remote copy) | `replication_verify.py` |
| Client offline cache | Byte-budget residency plan | `client/artifact_cache_plan.py` |
| Geo compute locality | Worker home affinity + registry bind | `geo_compute/locality.py`; `acquire/locality_bind.py` |
| Search incremental / query plan | Upsert batches + regional federation select | `search/index_incremental.py`; `query_plan.py` |
| Search entity / admin / multilingual | Offline resolve + hierarchy + lang merge | `entity_resolution.py`; `admin_hierarchy.py`; `multilingual_plan.py` |
| Tile incremental / CDN invalidate | Dirty-region rebuild + purge key plans | `tile/incremental_rebuild.py`; `cdn_invalidate_plan.py` |
| Raster change / pyramid | Temporal window jobs + overview ladders | `raster/change_detect_plan.py`; `pyramid_plan.py` |
| Client platform / decode offload | Adoption gates; Worker decode planner | `client/platform_strategy.py`; `decode_offload_plan.py` |
| Ops DR readiness | Nested DR score in `ops_readiness` | `disaster_recovery.py`; `recovery_evidence.py` |
| Acquire checkpoint | Idempotency resume/skip/DLQ plan | `acquire/checkpoint.py` |
| SDK API version | Python + TypeScript negotiate helpers | `meridian_client.api_version`; `apiVersion.ts` |
| Map-match bakeoff | Algo QC compare; winner null | `routing/map_match_algo_plan.py` |
| C03 discovery log | Hypothesis/experiment/decision ledger | `docs/engineering/research/C03_DISCOVERY_LOG.md` |
| Tile verify chain | Release→CAS→Range→decode checklist | `tile/verify_chain.py` |
| Ops observability | Per-service signal plans + evidence score | `ops/observability_plan.py` |
| Developer catalogue / local env | Public card filter + profile checklists | `developer/public_catalogue.py`; `local_env.py` |
| Native engine surface | Facade inventory; no SIMD/C++ scaffold | `native_surface.py`; `ENGINE_SURFACE.md` |
| Acquire quota enforce | Ticket accept/defer from quota plans | `acquire/quota_enforce.py` |
| Search cache keys / spatial index | Federated keys; GiST/XYZ inventory | `cache_keys.py`; `spatial_index_plan.py` |
| CH / offline package gates | Research-only; never production_wired | `ch_readiness.py`; `offline_package_gate.py` |
| Tile browser decode plan | verify_chain × decode_offload | `tile/browser_decode_plan.py` |
| Artifact locality | Region digests → worker homes | `geo_compute/artifact_locality.py` |
| Ops failure drills | Inject/recover evidence plans | `ops/failure_drill.py` |
| Raster reproject / distributed | Windowed CRS + AOI framing | `raster/reproject_plan.py`; `distributed_compute.py` |
| Developer usage / examples | Sample rollups + example catalogue | `usage_observe.py`; `example_apps.py` |
| Distributed graph | Per-region QC/CH/ALT/stitch jobs | `geo_compute/distributed_graph.py` |
| Parallel extract / artifact publish | Slot plans + CAS publication keys | `parallel_extract.py`; `artifact_publish.py` |
| Traffic / TD / backup / TLS / pool | Evidence-gated ops+routing boundaries | `traffic_boundary.py`; `time_dependent_plan.py`; `backup_plan.py`; `tls_plan.py`; `connection_pool_plan.py` |
| Deterministic tile archives | Stable manifest SHA-256 | `tile/deterministic_archive.py` |
| Search latency eval | User-facing p50/p95 samples | `search/latency_eval.py` |
| Native SIMD/C++ gates | Reject without measured refs | `native_simd_eval.py` |
| Spatial shard plans | XYZ pack + hierarchy; CLI plan-shards | `geo_compute/spatial_shard.py` |
| Acquire DLQ plans | Inventory/quarantine/retry-budget; CLI | `acquire/dlq_plan.py` |
| Developer auth / rate limits | Plans + SDK Bearer helpers | `developer/auth_plan.py`; SDK auth |
| Ops rollback | Checklist + DR fold | `ops/rollback_plan.py` |
| Multimodal gate | Never production_ready; graph_qc fold | `routing/multimodal_gate.py` |
| Reverse federation | Offline region select for lon/lat | `search/reverse_plan.py` |
| Hierarchical XYZ index | Parent/child + ancestor expand for incremental | `geo_compute/hierarchical_index.py` |
| Acquire backpressure / cancel | Admit/shed/pause + cancel_requested plans | `backpressure_plan.py`; `cancel_plan.py` |
| Autocomplete federation | Prefix region select; no invented aliases | `search/autocomplete_plan.py` |
| Native engine batch plan | Production vs research op gates | `native_batch_plan.py` |
| Tile multi-res pyramid | Zoom ladder plans; activatable=false | `tile/multires_plan.py` |
| CH publish gate | Never production_wired/publishable | `routing/ch_publish_gate.py` |
| Worker observability | Scheduler/worker signals; no bus | `ops/worker_observability.py` |
| QueryCache metrics | Hit-rate samples; TTL default 0 gate | `search/query_cache_metrics.py` |
| CAS integrity sample | Bounded digests; sample_ok not invented | `archive/integrity_sample_plan.py` |
| Vegetation catalogue | NDVI/EVI/NDWI inventory + gates | `raster/vegetation_catalogue.py` |
| Distributed vector-tile jobs | Shard encode framing; sequential prod | `geo_compute/vector_tile_jobs.py` |
| Public API contracts | Stable /v1 inventory + smoke plan | `developer/api_contract.py` |
| Map-match publish gate | Winner null without corpus+ADR | `routing/map_match_publish_gate.py` |
| SDK rate-limit helpers | Py+TS; reserve default 1 | `meridian_client.rate_limit`; `rateLimit.ts` |
| Lease expiry recovery | Requeue expired leases; no bus | `acquire/lease_recovery.py` |
| Regional tile publication | CDN-immutable CAS plans; no activate | `tile/regional_publication.py` |
| Client WASM eval | Gates retain WebGL2; no scaffold | `client/wasm_eval.py` |
| Native parallel batch | Chunked engine ops; no SIMD/C++ | `native_parallel_plan.py` |
| Temporal raster catalogue | Time-series cards + change pairs | `raster/temporal_catalogue.py` |
| Offline package publish | Gate compose; never soft-mode ready | `routing/offline_package_publish.py` |
| Layered cache invalidation | CDN + client zoom-band; no activate | `tile/cache_invalidation.py` |
| Cross-region aggregate | Capped merge of region results/digests | `geo_compute/cross_region_aggregate.py` |
| Usage dashboard gate | Never publishes without samples+refs | `developer/usage_observe.gate_usage_dashboard` |
| Spatial rank eval | Fixture MRR/hit@k; not live A/B | `search/spatial_rank_eval.py` |
| Migration rollback | Down-migration checklist + DR fold | `ops/migration_rollback.py` |
| Artifact replication | Prefer non-source replica regions; no health invent | `geo_compute/artifact_replication.py` |
| Admin federation | ISO country select; no membership invent | `search/admin_federation.py` |
| Idempotency store | File-backed completed keys; no bus | `acquire/idempotency_store.py` |
| Distributed schedule | Idempotency+quota+backpressure→workers | `acquire/distributed_schedule.py` |
| Turn-restriction gate | Completeness score; unknown stays unknown | `routing/turn_restriction_gate.py` |
| Graph partition plan | Caller partitions; no invented cuts | `routing/graph_partition.py` |
| Soft-mode publish gate | Compose inventory+soft_mode; never ready | `routing/soft_mode_publish_gate.py` |
| Native geom validate | validate_ring batch plans; no invent | `native_geom_validate.py` |
| Native coord transform | XYZ/WebMercator inventory; no PROJ/H3 | `native_coord_transform.py` |
| Search index generation | Regional/incremental; no doc invent | `search/index_generation.py` |
| Desktop adoption gate | Tauri/Electron unscaffolded | `client/desktop_adoption_gate.py` |
| HTTP Range verify | 206 plans; activation forbidden | `tile/http_range_verify.py` |
| Release rehearsal | Deploy+rollback compose; incomplete | `ops/graceful_deploy.py` |
| Worker recovery | Lease+cancel+DLQ compose; no bus | `acquire/worker_recovery.py` |
| Landmark route plan | ALT query framing; path null | `routing/landmark_route_plan.py` |
| Geographic query plan | Admin/bbox federation; no hits invent | `search/geographic_query_plan.py` |
| Federated QueryCache | Per-gen keys; TTL default 0 | `search/query_cache_federation.py` |
| Windowed raster pipeline | Reproject+pyramid+change compose | `raster/windowed_pipeline.py` |
| API fixture packs | Inventory+write plan; no sandbox | `developer/fixture_pack.py` |
| Storage recovery drill | Score evidence; drill_complete false | `ops/storage_recovery_drill.py` |
| Incremental locality | Dirty+placement; no blob copy | `geo_compute/incremental_locality.py` |
| C03 discovery log | Hypothesis/experiment/decision record | `docs/engineering/C03_DISCOVERY_LOG.md` |
| Hierarchical bakeoff | CH/ALT timing score; winner gated | `routing/hierarchical_bakeoff.py` |
| Parallel extract schedule | Extract slots → distributed workers | `acquire/parallel_schedule.py` |
| Offline cache compose | Offline pack + residency; no WebGL2 rewrite | `client/offline_cache_compose.py` |
| Multilingual search eval | Fixture MRR/hit@k; no translation invent | `search/multilingual_eval.py` |
| Deterministic tile publish | Manifest + regional CAS; no activate | `tile/deterministic_publish.py` |
| Failure injection drill | Ops drill + inject framing; incomplete | `ops/failure_injection_drill.py` |
| SDK smoke matrix | Py+TS fixture rows; reserve unchanged | `developer/sdk_smoke_matrix.py` |
| CAS replication gate | Site gap plan; no blob copy | `archive/cas_replication_gate.py` |
| COG catalogue | Asset cards require path; prefer GDAL | `raster/cog_catalogue.py` |
| Entity resolve eval | Fixture MRR; no merge invent | `search/entity_resolve_eval.py` |
| Checkpoint schedule | Recovery → distributed workers | `acquire/checkpoint_scheduler.py` |
| Incremental regional tiles | Dirty rebuild + CAS publish plan | `tile/incremental_regional.py` |
| Distributed observability | Services+workers; no scrape invent | `ops/distributed_observability.py` |
| Road class inventory | Highway counts; no speed invent | `routing/road_class_inventory.py` |
| Local test env | Profile+fixtures; no sandbox | `developer/local_test_env.py` |
| Cross-region query | Point/bbox select + capped aggregate | `geo_compute/cross_region_query.py` |
| Mobile adoption gate | native_mobile unscaffolded | `client/mobile_adoption_gate.py` |
| Retry budget compose | Budget+DLQ+backpressure; no bus | `acquire/retry_budget_compose.py` |
| Native spatial filters | filter_radius/aabb plans; no hits invent | `native_spatial_filter_plan.py` |
| CAS tile verify | CAS puts + verify_chain; no activate | `tile/content_addressed_verify.py` |
| Admin hierarchy eval | Fixture MRR; no membership invent | `search/admin_hierarchy_eval.py` |
| Terrain mosaic plan | COG elevation + mosaic windows | `raster/terrain_mosaic_plan.py` |
| TLS handshake drill | Evidence-gated; incomplete w/o file | `ops/tls_handshake_drill.py` |
| PITR drill | Evidence-gated; pitr_claimed false | `ops/pitr_drill.py` |
| Locality schedule | Region affinity → workers; no blob copy | `acquire/artifact_locality_schedule.py` |
| CDN Range compose | Publication + Range verify; no activate | `tile/cdn_range_compose.py` |
| Query latency compose | Latency + cache fold; TTL 0 | `search/query_latency_compose.py` |
| Native graph QC plan | scc/degrees plans; no invent | `native_graph_qc_plan.py` |
| Connection pool drill | Never enables PG budget | `ops/connection_pool_drill.py` |
| Access completeness | Per-key coverage; unknown≠no | `routing/access_completeness.py` |
| WebGPU eval | Retain WebGL2; no scaffold | `client/webgpu_eval.py` |
| Reproject benchmark | Prefer GDAL; winner gated | `raster/reproject_benchmark_plan.py` |
| Shard balance report | XYZ retained; no planet list | `geo_compute/shard_balance_report.py` |
| Multires tile verify | Pyramid + verify_chain; no activate | `tile/multires_verify.py` |
| Traffic publish gate | No speeds invented; OSM refused | `routing/traffic_publish_gate.py` |
| Map-match offline compose | Never production_wired | `routing/map_match_offline_compose.py` |
| Terrain window pipeline | slope/aspect/hillshade plans | `raster/terrain_window_pipeline.py` |
| Reverse+autocomplete compose | No places invented | `search/reverse_autocomplete_compose.py` |
| Parallel extract recovery | File-lease; no bus | `acquire/parallel_extract_recovery.py` |
| Incremental cross-region | XYZ; no global-in-RAM | `geo_compute/incremental_cross_region.py` |
| Native accel compose | simd/cxx stay false | `native_accel_compose.py` |
| WASM+offline compose | WebGL2 retained | `client/wasm_offline_compose.py` |
| DR evidence compose | PITR/TLS incomplete w/o files | `ops/dr_evidence_compose.py` |
| Hierarchical CH compose | Research-only routers | `routing/hierarchical_ch_compose.py` |
| Incremental federation | No entity ids invented | `search/incremental_federation.py` |
| Example smoke compose | No sandbox/keys | `developer/example_smoke_compose.py` |
| CAS+multires compose | Digests not invented | `tile/cas_multires_compose.py` |
| Vegetation+temporal compose | Prefer GDAL | `raster/vegetation_temporal_compose.py` |
