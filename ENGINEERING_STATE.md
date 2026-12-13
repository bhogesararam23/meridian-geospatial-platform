# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main` @ `c8a8ea2` (~233 commits since `ac03957`).

**CI:** Native Geo **success** (CH). Native Go **0.1.19** **success**. Canonical **success** on `c0e1abf` / `752b0e7` (~223 pin); later HEADs often queued — confirm before claiming. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.19** local).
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
- 1.3 serving checklist dry only unless port=55432.
- Tile parallel shards are research-only — production encode stays sequential.
- `MERIDIAN_PG_BUDGET` default off — do not enable in production without review.
- Drain middleware: `/health` and `/metrics` exempt from 503.
- Toy CH is research-only — engine `ch_research` / CLI `ch-parity` exist; not wired into router.
- Spatial subscriptions are interest records only — no Kafka/NATS/gRPC.
- Full `tests.test_python_sdk` can hang on PG — use isolated smoke or CI.
- HPMS / second-source eval is **not_admitted**; orientation still unknown.
- Never map `unknown` → asserted `no` (see `directionality.admission_rules`).

## Recently verified (this segment)

- Rust CH + engine facade; coverage overlap/gaps/change; second-source eval.
- COG plan_windows + mosaic_plan; renderer zoom invalidate.
- Ops evidence (PITR/TLS/supply-chain); lease heartbeat; Go **0.1.19** zip list.
- Catalogue↔CAS verify + stitch_readiness; alternatives QC + Python/TS SDKs.
- Directionality admission in graph QC; turn-restriction differentials.
- Canonical green on `752b0e7` / `c0e1abf`; Native Go green on `3e22a69`.

## Active next (15)

1. Confirm Canonical green on `c8a8ea2`+.
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable.
4. ADR-0018 / ADR-0017 owner review.
5. Actual PITR drill + TLS handshake + pip-audit evidence files.
6. GPU timing / real MVT fingerprint fixtures.
7. Soft-mode municipal ADA GIS rights review (per jurisdiction).
8. Cross-host acquire leases / distributed rate counters.
9. Opt-in multi-process encode vs sequential (scratch only).
10. DE ALT attach to generation when PG up.
11. Time-dependent only with admitted GTFS/open feed.
12. LICENSE blocked.
13. Do not activate spool / LICENSE / production flags.
14. Expand CH toward DE-scale only with measured evidence first.
15. Keep discovering integrated native/CAS/ops/raster units.
