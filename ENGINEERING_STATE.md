# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main` @ `3655ed8` (~335 commits since `ac03957`).

**CI:** Canonical **success** on `d25c29f`+; Native Geo **success** on `d25c29f` / release Dijkstra bi+alt smoke OK; Renderer **success** on `e418732`; Native Go **success** on `561c21d` (**0.1.21**). Do not re-audit. PG 5432/55432 connect probes hang (~40s) then abort — reserve/1.3/PITR **NOT RUN**; do not block on `meridian.db.connect`.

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
- Do not replace coverage XYZ cells with geohash.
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
- Spatial subscriptions are interest records only — no Kafka/NATS/gRPC.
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

## Recently verified (this segment)

- Spatial `match_structure_gap` + CLI `structure-gap-match`.
- Map-match snap-path jumps; verification suite map_match fold-in.
- Rust engine facade `route_edge_fraction` / `edge_graph_from_rows`.
- Renderer prefetchCoveringTiles + prefetchMisses.
- CAS incoming staleness report + integrity audit fold-in.
- Graph QC self-loops; Go acquire **0.1.21** rate_limited metrics.
- Canonical green on `d25c29f`; Renderer green on `e418732`.

## Active next (15)

1. Confirm Canonical + Native Go on `3452823` / `561c21d`+.
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable.
4. ADR-0018 / ADR-0017 owner review.
5. Actual PITR drill + TLS handshake + pip-audit + CAS integrity evidence files.
6. GPU timing / real archive MVT fingerprints.
7. Soft-mode municipal ADA GIS rights review (per jurisdiction).
8. Cross-host acquire leases / distributed rate counters (measure first).
9. Opt-in multi-process encode vs sequential (scratch only).
10. DE ALT attach to generation when PG up.
11. Time-dependent only with admitted GTFS/open feed.
12. LICENSE blocked.
13. Do not activate spool / LICENSE / production flags.
14. Expand CH toward DE-scale only with measured evidence first.
15. Keep discovering integrated native/CAS/ops/raster/renderer/routing units.
