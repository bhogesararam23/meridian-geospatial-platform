# Engineering state

**Updated:** 2026-12-13 (Campaign 03).

**Branch:** `main` @ prefer `git rev-parse HEAD` (~440+ commits since `ac03957`; **300** since `4bdfec5`).

**CI:** Canonical **success** majority through `4a6437e`…`0ef197b` continuum (`f519e5a`/`acc6ca6` earlier); fixture fixes `ca859e2`/`575f6d5`; confirm latest HEAD (`5318f53`+). Native Geo **success** on `8f7e577`. Native Go **0.1.22**. PG — reserve/1.3/PITR **NOT RUN**.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM/WebGPU not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.22**).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with H3/S2/geohash without measured evidence.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/… research-only; COG/snap stay GDAL/planar; reproject prefer GDAL.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality / accessibility / DEM / sidewalks / default speeds.
- Do not map OSM into open product (evaluation_only).
- TLS/PITR/supply-chain: config/lockfiles alone ≠ complete — use `ops.recovery_evidence` / tls_handshake_drill / pitr_drill.
- Lab registry native ALT entries must stay **optional**.
- meridian_test / PG connect can hang — kill and mark NOT RUN; do not block.
- Importing `tests.db_util` calls `pg_available()` at import — prefer isolated tests without it.
- 1.3 serving checklist dry only unless port=55432.
- Tile parallel / regional encode plans are research-only — production encode stays sequential.
- `MERIDIAN_PG_BUDGET` default off — connection_pool_drill never enables it.
- Drain middleware: `/health` and `/metrics` exempt from 503.
- Toy CH is research-only — not wired into router.
- Spatial subscriptions / worker-registry / job-protocol / distributed schedule are file records only — no Kafka/NATS/gRPC.
- Full `tests.test_python_sdk` can hang on PG — use isolated smoke or CI.
- HPMS / USGS NTD / BTS NTAD / second-source eval is **not_admitted**; USGS NTD HERE lineage quarantine.
- Never map `unknown` → asserted `no` (directionality / access completeness / admission_rules).
- Acquire scheduler/worker-loop/scheduled_go never bypasses Python dataset authorization.
- Renderer residencyReport / tile window / fingerprintDecodedTile / prefetch plans are CPU hints — not RSS/GPU/screenshots.
- Soft-mode rights_review_checklist never auto-admits; soft_mode_gate never sets production_ready.
- Production `MERIDIAN_RATELIMIT_RESERVE` default stays **1**.
- Go drain (0.1.20+) rejects; **0.1.21** rate_limited; **0.1.22** job_protocol parse.
- offline-nav `verify_package_structure` is **opt-in**.
- Sparse fixtures are hand-built test graphs — not production coverage.
- CAS integrity evidence requires sample_ok=true — inventory alone insufficient.
- Search relevance/autocomplete/reverse/multilingual/entity/admin eval are fixture MRR/hit@k only — not live A/B.
- geo_compute region plans cap `max_regions` — never materialize a planet tile list / global-in-RAM.
- Incremental / locality / fingerprint plans do not invent dirty regions or digests.
- Tile plans (Range/CDN/deterministic/incremental-regional/CAS verify) never activate tilesets.
- Artifact replication / cas_replication_gate / locality schedule never copy remote blobs.
- Hierarchical / CH / ALT / TD / offline / bakeoff / soft-mode / turn / graph_partition / directionality / access gates never enable production routers without ADR.
- QueryCache is in-process only; TTL default **0**.
- SDK / fixture / local_test_env / api negotiate never invent live API results or hosted sandboxes.
- Client desktop/mobile/WebGPU/WASM gates never rewrite WebGL2 without measured evidence.
- Deploy / DR / observability / failure / storage / TLS / PITR / connection-pool drills need live evidence; config alone ≠ complete.
- native_* plans never adopt SIMD/C++/PROJ or invent op results.
- vegetation / cog / terrain mosaic / reproject benchmark never invent pixels/licences/speedups; prefer GDAL.
- developer auth/rate_limit never invent keys or raise reserve.

## Recently verified (this segment)

- Campaign 03 **300 commits** from `4bdfec5` (**300-commit milestone**): partitioned geo_compute (shard balance, incremental cross-region); distributed acquire (parallel extract recovery); routing (traffic/map-match/offline/CH compose); search (reverse+autocomplete, incremental federation); native accel compose; tiles (multires verify, CAS+multires); ops DR evidence; developer example smoke; client WASM+offline; raster terrain windows + vegetation/temporal; C03 discovery log.
- Canonical **success** majority through post-230 continuum; confirm HEAD `5318f53`+.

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
