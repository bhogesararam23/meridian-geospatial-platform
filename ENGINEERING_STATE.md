# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (~131 commits since `ac03957`).

**CI:** Native Go **0.1.16** success; Native Geo success on MRALT01.
Go **0.1.17** pushed (incoming purge). Confirm latest HEAD. Do not re-audit.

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
- Terrain/…/corridor-aabb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality; `unknown` ≠ source-asserted `no`.
- Do not map OSM into open product (evaluation_only).
- HPMS Facility Type one-way ≠ geometry orientation — do not invent yes/reverse.
- Do not invent accessibility/ADA or DEM grades — multipliers are caller-supplied only.
- TLS/PITR: config files alone ≠ complete (need handshake / drill evidence).
- Digraph CLI wall spawn-dominated; undirected grid: uni beats bi/ALT.
- **DE mrgbin ALT (nodes):** settled **0.16×** uni; bi **0.95×**; table **~10.24 MiB** / 8 L.
- **DE edge-fraction ALT + f-prune:** cost equal 8/8; query wall **~0.05×** Dijkstra.
- No fake global graph coverage; DE border **0.078%**; stitch equal=10; MRGOVL01 local `7e405fef…`.
- Lab registry native ALT entries must stay **optional** (no binary in Canonical CI).
- meridian_test probe can hang — do not block campaign on unreachable PG.
- 1.3 serving checklist dry only — current env port 5432 ≠ pilot 55432.

## Recently verified (this segment)

- Edge ALT keep-alive + **MRALT01** sidecar + CAS publish helpers.
- Go **0.1.16** rate-table; **0.1.17** `.incoming-` purge (Python+Go).
- Accessibility / terrain / multimodal / map-match QC helpers.
- Catalogue retire/pin/audit/`mralt`; coverage freshness + conflict Q&A.
- Renderer TileCache + geometryFingerprint; GC protect for alt keys.
- Native Geo CI **success** on MRALT01; renderer-quality **success**.

## Active next (15)

1. Confirm Canonical + Native Go **0.1.17** green on latest HEAD.
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test reachable.
4. ADR-0018 owner acceptance; ADR-0017 review.
5. Actual PITR drill + TLS handshake evidence.
6. GPU timing beyond draw-budget CPU estimate.
7. Soft-mode attribute inventory (no OSM product merge).
8. Cross-host acquire leases / distributed rate counters.
9. Visual regression harness using geometryFingerprint on real tiles.
10. Windowed COG geographic correctness fixtures.
11. Attach mralt locator into generation stats when DE ALT is published.
12. Time-dependent / transit routing research only with admitted feeds.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
