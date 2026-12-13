# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main` @ `44911c243cafcef7cc07f0087739cc69e031a594` (~167 commits since `ac03957`; pin after lifecycle commit).

**CI:** Canonical success on generation_id / recent HEAD; docs green. Confirm Canonical on latest map-match/renderer pushes. Do not re-audit.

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
- Drain middleware: `/health` and `/metrics` exempt from 503.

## Recently verified (this segment)

- MRALT catalogue `generation_id` fix; `find_mralt_for_graph`; MrgbinRouter auto-discovers `.mralt`.
- Local DE MRALT01: 4 landmarks, 5.4 MB, publish+verify scratch CAS; ALT vs Dijkstra cost match (settled 7083).
- Soft-mode source research catalogue + coverage Q&A gaps; OSM fillers blocked.
- Lease inventory (non-destructive); parallel encode makespan bench; time-dependent feed guard.
- Archive GC text reports; multi-worker reserve analytical model; renderer invalidate/visibility budget.
- Map-match QC attached to service (`matches` + `qc`); QC prefers list over count.
- Artifact lifecycle recognizes MRALT01 sidecars.

## Active next (15)

1. Confirm Canonical / renderer CI green on latest HEAD.
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable.
4. ADR-0018 / ADR-0017 owner review.
5. Actual PITR drill + TLS handshake evidence.
6. `pip-audit --run` when tool installed; record evidence.
7. GPU timing / real MVT fingerprint fixtures.
8. Soft-mode municipal ADA GIS rights review (per jurisdiction) — not OSM merge.
9. Cross-host acquire leases / distributed rate counters.
10. Opt-in multi-process encode bench vs sequential (scratch only).
11. DE ALT+mralt e2e already local — optional attach to generation when PG up.
12. Time-dependent only with admitted GTFS/open feed.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems (CH/CRP research, global partition set).
