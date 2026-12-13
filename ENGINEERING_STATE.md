# Engineering state

**Updated:** 2026-12-13 (Campaign 03).

**Branch:** `main` @ prefer `git rev-parse HEAD` (~420+ commits since `ac03957`; **276+** since `4bdfec5`).

**CI:** Canonical **success** majority through `4a6437e`…`0ef197b` continuum (`f519e5a`/`acc6ca6` earlier); fixture fixes `ca859e2`/`575f6d5`; confirm latest HEAD (`5009c70`+). Native Geo **success** on `8f7e577`. Native Go **0.1.22**. PG — reserve/1.3/PITR **NOT RUN**.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.22**).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with H3/S2/geohash without measured evidence.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/… research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality / accessibility / DEM / sidewalks / default speeds.
- Do not map OSM into open product (evaluation_only).
- TLS/PITR/supply-chain: config/lockfiles alone ≠ complete — use `ops.recovery_evidence`.
- Lab registry native ALT entries must stay **optional**.
- meridian_test / PG connect can hang — kill and mark NOT RUN; do not block.
- Importing `tests.db_util` calls `pg_available()` at import — prefer isolated tests without it.
- 1.3 serving checklist dry only unless port=55432.
- Tile parallel / regional encode plans are research-only — production encode stays sequential.
- `MERIDIAN_PG_BUDGET` default off — do not enable in production without review.
- Drain middleware: `/health` and `/metrics` exempt from 503.
- Toy CH is research-only — not wired into router.
- Spatial subscriptions / worker-registry / job-protocol are file records only — no Kafka/NATS/gRPC.
- Full `tests.test_python_sdk` can hang on PG — use isolated smoke or CI.
- HPMS / USGS NTD / BTS NTAD / second-source eval is **not_admitted**; USGS NTD HERE lineage quarantine.
- Never map `unknown` → asserted `no` (see `directionality.admission_rules` / `access_inventory`).
- Acquire scheduler/worker-loop/scheduled_go never bypasses Python dataset authorization.
- Renderer residencyReport / tile window / fingerprintDecodedTile / prefetch plans are CPU hints — not RSS/GPU/screenshots.
- Soft-mode rights_review_checklist never auto-admits; soft_mode_gate never sets production_ready.
- Production `MERIDIAN_RATELIMIT_RESERVE` default stays **1**.
- Go drain (0.1.20+) rejects; **0.1.21** rate_limited; **0.1.22** job_protocol parse.
- offline-nav `verify_package_structure` is **opt-in**.
- Sparse fixtures are hand-built test graphs — not production coverage.
- CAS integrity evidence requires sample_ok=true — inventory alone insufficient.
- `incoming_staleness_report` / integrity audit never delete leftovers — use purge_tmp after review.
- Search relevance/autocomplete/reverse/multilingual/entity eval are fixture MRR/hit@k only — not live A/B.
- geo_compute region plans cap `max_regions` — never materialize a planet tile list in one process.
- Incremental recompute / locality plans do not invent dirty regions beyond explicit ids / bbox expansion.
- Tile metadata_validate / verify_chain / cdn_invalidate / CAS tile keys / offline packs / deterministic_publish / incremental_regional never activate tilesets.
- Artifact replication / cas_replication_gate / artifact_locality never copy remote blobs.
- Hierarchical / CH / ALT / TD / offline / bakeoff / soft-mode / turn-restriction / graph_partition gates never enable production routers without ADR.
- QueryCache is in-process only; TTL default **0**; federated generation_ids optional.
- HTTP Range plans / http_range_verify do not activate tilesets.
- SDK fixtures / api_version / sdk_smoke_matrix / local_test_env never invent live API results or hosted sandboxes.
- Speed / road_class inventory does not invent default km/h tables.
- Client artifact_cache / decode_offload / platform_strategy / offline_maps / desktop_adoption / offline_cache_compose never rewrite WebGL2 without evidence.
- Deploy / quota / DR / observability / failure_drill / graceful_deploy / storage_recovery_drill / failure_injection_drill / distributed_observability need live evidence for completion.
- Search planners do not invent membership/translations/coords; spatial_index rejects H3 without evidence.
- `ops_readiness` DR gate never sets `dr_complete`; require_disaster_recovery is opt-in.
- Developer public_catalogue never invents licence/admission; evaluation_only never product_publishable.
- time_dependent_plan never invents GTFS; production_enabled stays false.
- traffic_boundary refuses OSM/evaluation_only and invents no speeds.
- Map-match algo bakeoff winner stays null without regional evidence.
- native_surface / native_simd_eval / native_geom_validate / native_coord_transform never adopt SIMD/C++/PROJ without measured refs.
- search.latency_eval does not invent live A/B timings.
- mode_profile_inventory / soft_mode_publish_gate never set soft_mode production_ready.
- connection_pool_plan never enables MERIDIAN_PG_BUDGET.
- SDK auth helpers never mint credentials.
- tile.multires_plan never activates tilesets.
- vegetation_catalogue / cog_catalogue never invent reflectance/pixels/licences; COG requires path.
- integrity_sample_plan never invents sample_ok or deletes leftovers.
- query_cache_metrics / query_cache_federation never invent live A/B or change TTL default 0.
- SDK rate_limit helpers never raise MERIDIAN_RATELIMIT_RESERVE.
- api_contract inventory never invents endpoints or hosted sandboxes.
- vector_tile_jobs never activates tilesets; encode stays sequential.
- map_match_publish_gate never production_wires; winner null without corpus.
- worker_observability invents no scrape targets or message buses.
- ch_publish_gate never sets production_wired or publishable.
- native_parallel_plan / native_batch_plan never adopt SIMD/C++ or invent op results.
- entity_federation / admin_federation / geographic_query_plan never invent membership or merges.
- wasm_eval never scaffolds crates; WebGL2 retained.
- regional_publication never activates tilesets.
- lease_recovery / worker_recovery / distributed_schedule / parallel_schedule / checkpoint_scheduler never invent owners or auto-write tickets; no bus.
- temporal_catalogue never invents acquisition times or licences.
- spatial_rank_eval / entity_resolve_eval do not invent place membership or live A/B.
- migration_rollback never executes SQL or invents complete without evidence.
- gate_usage_dashboard never publishes without samples+refs; published stays false.
- cross_region_aggregate / cross_region_query never load global payloads into RAM.
- cache_invalidation never activates tilesets or invents CDN purges.
- offline_package_publish never auto-admits soft-mode.
- spatial_shard / hierarchical_index never replace XYZ with H3/S2.
- dlq/backpressure/cancel plans never bypass authorization or auto-replay.
- autocomplete_plan does not invent translations or completions.
- reverse_plan does not invent place membership or query PostGIS.
- multimodal_gate never sets production_ready or invents transfers/GTFS.
- developer auth/rate_limit plans never invent keys or raise reserve.
- dlq_plan never auto-replays; retry budgets gate further attempts.
- turn_restriction_gate / graph_partition / landmark_route_plan / hierarchical_bakeoff never invent rows/cuts/distances/speedups or production-wire.
- index_generation never invents documents or translations.
- desktop_adoption_gate / graceful_deploy never scaffold or complete without live evidence.
- idempotency_store never invents completions.
- windowed_pipeline never invents elevations or activates products.
- mobile_adoption_gate never scaffolds native apps.
- retry_budget_compose never invents infinite retries or auto-replays DLQ.
- native_spatial_filter_plan never invents hits or adopts SIMD/C++.
- content_addressed_verify never activates tilesets or invents digests.
- admin_hierarchy_eval never invents membership/translations.
- terrain_mosaic_plan never invents DEM values.
- tls_handshake_drill / pitr_drill never claim complete from config alone.
- directionality_completeness never maps unknown→no.
- api_version_negotiate_plan never invents endpoints or sandboxes.
- region_fingerprint_store never invents digests or dirty sets.
- artifact_locality_schedule never copies blobs or opens a bus.
- cdn_range_compose never activates tilesets or invents CDN purges.
- query_latency_compose never invents timings or changes TTL default 0.
- native_graph_qc_plan never invents connectivity or production-wires.
- connection_pool_drill never enables MERIDIAN_PG_BUDGET.

## Recently verified (this segment)

- Campaign 03 **270 commits** from `4bdfec5`: global compute (+fingerprint store); distributed acquire (+locality schedule); routing gates (+directionality completeness); search federation/eval; native geom+coord+filters; tiles; ops drills (TLS/PITR/failure/storage)+observability; developer fixtures/SDK/local env/API negotiate; client mobile/desktop gates; raster windowed+COG+terrain mosaic; C03 discovery log; prior 200–260 stack intact.
- Canonical **success** majority through post-230 continuum; confirm HEAD `b6c5714`+.

## Active next (15)

1. Confirm Canonical green on latest HEAD.
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable.
4. ADR-0018 / ADR-0017 owner review.
5. Actual PITR drill + TLS handshake + pip-audit + CAS integrity evidence files.
6. Soft-mode municipal ADA GIS rights review (per jurisdiction).
7. Time-dependent only with admitted GTFS/open feed.
8. LICENSE blocked.
9. Do not activate spool / LICENSE / production flags.
10. Expand CH toward DE-scale only with measured evidence first.
11. Pedestrian/cycling routing only behind soft_mode_gate + rights review.
12. Renderer/WebGPU research only with measured benefit vs WebGL2.
13. Measure QueryCache hit rates under real DE search load when PG up.
14. Pair deploy_plan with live drain probes when gateway up.
15. Keep discovering integrated global-compute / routing / client / ops units.
