# Engineering state

**Updated:** 2026-12-13 (Campaign 03 start).

**Branch:** `main` = `origin/main` @ `4bdfec5` (~343 commits since `ac03957`; Campaign 03 commits land after this pin).

**CI:** Canonical **success** on `4bdfec5` / `7bf1c1a` / `1ac43e4` chain; Native Go **0.1.21**. Do not re-audit. PG 5432/55432 connect probes hang — reserve/1.3/PITR **NOT RUN**; do not block on `meridian.db.connect`.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.21** local).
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
- Tile parallel shards are research-only — production encode stays sequential.
- `MERIDIAN_PG_BUDGET` default off — do not enable in production without review.
- Drain middleware: `/health` and `/metrics` exempt from 503.
- Toy CH is research-only — not wired into router.
- Spatial subscriptions / worker-registry are file records only — no Kafka/NATS/gRPC.
- Full `tests.test_python_sdk` can hang on PG — use isolated smoke or CI.
- HPMS / USGS NTD / BTS NTAD / second-source eval is **not_admitted**; USGS NTD HERE lineage quarantine.
- Never map `unknown` → asserted `no` (see `directionality.admission_rules`).
- Acquire scheduler/worker-loop/scheduled_go never bypasses Python dataset authorization.
- Renderer residencyReport / tile window / fingerprintDecodedTile / prefetch plans are CPU hints — not RSS/GPU/screenshots.
- Soft-mode rights_review_checklist never auto-admits.
- Production `MERIDIAN_RATELIMIT_RESERVE` default stays **1**.
- Go drain (0.1.20+) rejects new tickets with `cancelled` until quit; **0.1.21** adds `rate_limited` metric.
- offline-nav `verify_package_structure` is **opt-in**.
- Sparse fixtures are hand-built test graphs — not production coverage.
- CAS integrity evidence requires sample_ok=true — inventory alone insufficient.
- `incoming_staleness_report` / integrity audit never delete leftovers — use purge_tmp after review.
- Search relevance_eval is fixture MRR/hit@k only — not live A/B quality claims.
- geo_compute region plans cap `max_regions` — never materialize a planet tile list in one process.

## Recently verified (this segment)

- Campaign 03: `meridian.geo_compute` XYZ `plan_xyz_regions` / assign / balance + CLI.
- Campaign 03: `acquire.worker_registry` file heartbeats + CLI (no message bus).
- Campaign 03: `search.relevance_eval` fixture hit@k / MRR + CLI.
- Prior Campaign 02: structure-gap match, map-match QC, engine edge-fraction, Go 0.1.21.
- Canonical green on `4bdfec5` (route-verify + NBR fix chain).

## Active next (15)

1. Confirm Canonical green after Campaign 03 infra commits.
2. Distributed job leases protocol between Go workers and Python (file/HTTP first).
3. Tile regional partition encode planner (research; production sequential).
4. Native engine API consolidation (geometry/index/graph surface).
5. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
6. Reserve=8 scratch when meridian_test reachable.
7. ADR-0018 / ADR-0017 owner review.
8. Actual PITR drill + TLS handshake + pip-audit + CAS integrity evidence files.
9. Soft-mode municipal ADA GIS rights review (per jurisdiction).
10. Time-dependent only with admitted GTFS/open feed.
11. LICENSE blocked.
12. Do not activate spool / LICENSE / production flags.
13. Expand CH toward DE-scale only with measured evidence first.
14. Cross-region query planner on XYZ partitions (no global RAM).
15. Keep discovering integrated global-compute / routing / raster / client units.
