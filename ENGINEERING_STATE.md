# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main` @ `a26d7d5` (~275 commits since `ac03957`).

**CI:** Canonical **success** on `ecad708` / `d97b221` / `8fd7934` (and earlier through `020452d` / `a16da46`). Confirm `a26d7d5`+ before claiming. Native Go **success** on `e92c61a` / `a16da46`. Do not re-audit. PG 55432/5432 unreachable locally this segment — reserve/1.3/PITR NOT RUN.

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
- Full `tests.test_python_sdk` can hang on PG — use isolated smoke (`test_sdk_map_match_summary`) or CI.
- HPMS / USGS NTD / BTS NTAD / second-source eval is **not_admitted**; USGS NTD has HERE lineage quarantine.
- Never map `unknown` → asserted `no` (see `directionality.admission_rules`).
- Acquire scheduler/worker-loop/scheduled_go never bypasses Python dataset authorization.
- Renderer residencyReport is CPU byte hints — not RSS/GPU.
- Soft-mode rights_review_checklist never auto-admits.
- Production `MERIDIAN_RATELIMIT_RESERVE` default stays **1**.

## Recently verified (this segment)

- Acquire: scheduler, ticket-file loop, scheduled_go bridge.
- CAS: retention-plan, S3 multipart stale abort, lifecycle `gc_protect_plan`, catalogue orphans CLI.
- Graph: NTD/NTAD quarantine, dangling/orphan QC, offline-nav QC fold.
- Coverage subscription-match + soft-mode rights CLI/intel Q&A.
- Tile-cache residency; raster `stats_plan` + `metadata_qc`; map-match transition breaks + SDKs.
- Gateway `summarize_trial` + `usage reserve-trial-summarize` CLI.
- Time-dependent known feed formats + multimodal coupling guard.
- Lab `ch_native_parity`; Canonical green through `8fd7934` / `020452d` / `a16da46`.

## Active next (15)

1. Confirm Canonical green on `a26d7d5`+.
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable (`usage reserve-trial-summarize` ready).
4. ADR-0018 / ADR-0017 owner review.
5. Actual PITR drill + TLS handshake + pip-audit evidence files.
6. GPU timing / real MVT fingerprint fixtures.
7. Soft-mode municipal ADA GIS rights review (per jurisdiction) — checklist ready.
8. Cross-host acquire leases / distributed rate counters (measure first).
9. Opt-in multi-process encode vs sequential (scratch only).
10. DE ALT attach to generation when PG up.
11. Time-dependent only with admitted GTFS/open feed.
12. LICENSE blocked.
13. Do not activate spool / LICENSE / production flags.
14. Expand CH toward DE-scale only with measured evidence first.
15. Keep discovering integrated native/CAS/ops/raster/renderer units.
