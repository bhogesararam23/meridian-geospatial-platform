# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main` @ `859e9fa` (~152 commits since `ac03957`).

**CI:** Native Go **0.1.17** success. Native Geo success on MRALT01.
Confirm latest HEAD Canonical. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.17** local).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/… research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality / accessibility / DEM / sidewalks.
- Do not map OSM into open product (evaluation_only).
- TLS/PITR/supply-chain: config/lockfiles alone ≠ complete.
- Lab registry native ALT entries must stay **optional**.
- meridian_test / PG connect can hang — kill and mark NOT RUN; do not block.
- 1.3 serving checklist dry only unless port=55432.
- Tile parallel shards are research-only — production encode stays sequential.
- `MERIDIAN_PG_BUDGET` default off — do not enable in production without review.

## Recently verified (this segment)

- Edge ALT + **MRALT01** + CAS + `stats.mralt` + GC protect.
- Go **0.1.16** rate-table; **0.1.17** `.incoming-` purge (CI green).
- Accessibility / terrain / multimodal / map-match QC / soft-mode inventory.
- Catalogue retire/pin/audit; coverage conflict+freshness Q&A.
- Renderer TileCache + visual fingerprint lab (20 entries).
- Tile spool recovery_report + shard_plan; COG geo window tests.
- Supply-chain probe; DB connection budget + opt-in connect + `/metrics` gauges
  (gauges test **NOT RUN** locally — PG hang; CI Canonical expected).
- Gateway process-local drain flag on lifespan shutdown.

## Active next (15)

1. Confirm Canonical green on latest HEAD (incl. metrics gauges + drain).
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable.
4. ADR-0018 / ADR-0017 owner review.
5. Actual PITR drill + TLS handshake evidence.
6. `pip-audit --run` when tool installed; record evidence.
7. GPU timing / real MVT fingerprint fixtures.
8. Soft-mode admitted source research (not OSM product merge).
9. Cross-host acquire leases / distributed rate counters.
10. Opt-in multi-process encode bench vs sequential (scratch only).
11. Middleware 503 when draining (wire drain.is_draining).
12. DE ALT publish end-to-end with mralt attach (local CAS only).
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
