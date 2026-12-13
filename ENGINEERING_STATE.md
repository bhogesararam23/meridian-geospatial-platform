# Engineering state

**Updated:** 2026-12-13 (Campaign 03).

**Branch:** `main` = `origin/main` @ `c742480` (~352 commits since `ac03957`; wave-3 lands after this pin).

**CI:** Canonical **success** on `4bdfec5` chain; confirm after Campaign 03 pushes. Native Go **0.1.22** (job_protocol). PG 5432/55432 connect probes hang — reserve/1.3/PITR **NOT RUN**; do not block on `meridian.db.connect`.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.22** local).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with H3/S2/geohash without measured evidence.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/… research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality / accessibility / DEM / sidewalks.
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
- Never map `unknown` → asserted `no` (see `directionality.admission_rules`).
- Acquire scheduler/worker-loop/scheduled_go never bypasses Python dataset authorization.
- Renderer residencyReport / tile window / fingerprintDecodedTile / prefetch plans are CPU hints — not RSS/GPU/screenshots.
- Soft-mode rights_review_checklist never auto-admits.
- Production `MERIDIAN_RATELIMIT_RESERVE` default stays **1**.
- Go drain (0.1.20+) rejects new tickets with `cancelled` until quit; **0.1.21** rate_limited; **0.1.22** job_protocol parse.
- offline-nav `verify_package_structure` is **opt-in**.
- Sparse fixtures are hand-built test graphs — not production coverage.
- CAS integrity evidence requires sample_ok=true — inventory alone insufficient.
- `incoming_staleness_report` / integrity audit never delete leftovers — use purge_tmp after review.
- Search relevance_eval is fixture MRR/hit@k only — not live A/B quality claims.
- geo_compute region plans cap `max_regions` — never materialize a planet tile list in one process.
- Incremental recompute plans do not invent dirty regions beyond explicit ids / bbox expansion.

## Recently verified (this segment)

- Campaign 03: XYZ `geo_compute` + cross-region fan-out + incremental recompute planner.
- Campaign 03: `worker_registry` + `job_protocol` (Python) + Go **0.1.22** `ParseJobTicket`.
- Campaign 03: `search.relevance_eval`; tile `region_encode_plan` (research).
- Campaign 03: Rust `engine` facade — ring validate / PIP / tile_xy / graph components / terrain grids.
- Local: engine:: 8 OK; go test OK; Python geo/job/tile/relevance suites OK.

## Active next (15)

1. Confirm Canonical + Native Go CI after Campaign 03 HEAD.
2. Wire job_protocol tickets into AcquireScheduler / Go worker path (opt-in).
3. Native engine batch CLI / FFI surface for validate_ring + filter ops.
4. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
5. Reserve=8 scratch when meridian_test reachable.
6. ADR-0018 / ADR-0017 owner review.
7. Actual PITR drill + TLS handshake + pip-audit + CAS integrity evidence files.
8. Soft-mode municipal ADA GIS rights review (per jurisdiction).
9. Time-dependent only with admitted GTFS/open feed.
10. LICENSE blocked.
11. Do not activate spool / LICENSE / production flags.
12. Expand CH toward DE-scale only with measured evidence first.
13. Distributed raster window jobs over XYZ regions.
14. Search relevance fixtures against real DE gazetteer sample (offline).
15. Keep discovering integrated global-compute / routing / client / ops units.
