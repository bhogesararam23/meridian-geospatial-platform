# Engineering state

**Updated:** 2026-12-13 (Campaign 03).

**Branch:** `main` @ prefer `git rev-parse HEAD` (~410+ commits since `ac03957`; ~100+ since `4bdfec5`).

**CI:** Canonical **success** through developer/verify_chain/CH readiness/language ledger; confirm latest HEAD. Native Geo **success** on `8f7e577`. Native Go **0.1.22**. PG — reserve/1.3/PITR **NOT RUN**.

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
- Search relevance/autocomplete/reverse eval are fixture MRR/hit@k only — not live A/B.
- geo_compute region plans cap `max_regions` — never materialize a planet tile list in one process.
- Incremental recompute plans do not invent dirty regions beyond explicit ids / bbox expansion.
- Tile metadata_validate / verify_chain / cdn_invalidate never activate tilesets (`activatable` false).
- Artifact replication_plan / replication_verify never copy remote blobs — local CAS check only.
- Hierarchical route plan does not enable toy CH/ALT in production routers.
- QueryCache is in-process only — not distributed coherence; `MERIDIAN_SEARCH_QUERY_CACHE_TTL` default **0** (off).
- HTTP Range plans do not activate tilesets.
- SDK fixtures are offline evaluation documents — not live API results.
- Speed profile inventory does not invent default km/h tables.
- Client artifact_cache_plan does not fetch/delete artifacts or activate tilesets.
- Deploy plan / quota plan / DR plan are planning only — live evidence required for completion claims.
- Search index_incremental / query_plan / entity_resolution / admin_hierarchy do not write generations or invent membership.
- `ops_readiness` DR gate never sets `dr_complete`; require_disaster_recovery is opt-in.
- Tile incremental_rebuild / raster change_detect / pyramid plans do not encode or invent pixels.
- Client platform_strategy never rewrites WebGL2 without measured evidence.
- Map-match algo bakeoff winner stays null without regional evidence.
- geo_compute locality does not move artifacts or start workers.
- SDK api_version negotiate does not invent server endpoints.
- Decode offload / platform_strategy never rewrite WebGL2 without measured speedup.
- native_surface inventory does not invoke meridian-geo or claim SIMD.
- Search spatial_rank / multilingual_plan do not invent coords or translations.
- Tile cdn_invalidate_plan never calls a CDN or activates tilesets.
- Developer public_catalogue never invents licence/admission; evaluation_only never product_publishable.
- Ops observability_plan config alone ≠ complete.
- geo_compute artifact_locality does not replicate CAS blobs.
- Offline package gate / CH readiness never set production_ready/wired.

## Recently verified (this segment)`n`n- Campaign 03 (~100+ commits from `4bdfec5`): locality+checkpoint; search incremental/query/entity/admin/multilingual/spatial; tile rebuild/CDN/verify_chain; raster change/pyramid; client platform/decode; SDK api_version (Py+TS); ops DR/observability; developer catalogue/local_env; native ENGINE_SURFACE; prior C03 stack.
- Canonical **success** through spatial_rank + WORKSTREAM pin + multilingual + TS SDK; Native Geo **success** on `8f7e577`.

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
