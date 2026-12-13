# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (~107 commits since `ac03957`).

**CI:** Native Go **success** on **0.1.15**. Canonical **success** on lab
optional fix. Confirm latest HEAD. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.15** local).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with geohash.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/…/corridor-aabb/overlaps-any Rust research-only; COG/snap stay GDAL/planar.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality; `unknown` ≠ source-asserted `no`.
- Do not map OSM into open product (evaluation_only).
- HPMS Facility Type one-way ≠ geometry orientation — do not invent yes/reverse.
- TLS/PITR: config files alone ≠ complete (need handshake / drill evidence).
- Digraph CLI wall spawn-dominated; undirected grid: uni beats bi/ALT.
- **DE mrgbin ALT (nodes):** settled **0.16×** uni; bi **0.95×**; table **~10.24 MiB** / 8 L.
- **DE edge-fraction ALT + f-prune:** cost equal 8/8; query wall **~0.05×** Dijkstra.
- No fake global graph coverage; DE border **0.078%**; stitch equal=10; MRGOVL01 local `7e405fef…`.
- Lab registry native ALT entries must stay **optional** (no binary in Canonical CI).

## Recently verified (Campaign 02)

- CI gate; directionality + uncertainty; GC concurrent-put + overlay protect.
- Go **0.1.15** rate-per-sec + file leases + Python batch bridge.
- DE partition stitch; ADR-0018 proposed; MRGOVL01 + catalogue + lifecycle.
- DE node ALT + edge-fraction ALT f-prune; renderer draw-budget; lab 19 entries.
- Coverage intel ↔ uncertainty.

## Active next (15)

1. Confirm Actions green on `2a3f3a8`+.
2. Owner spool vs 1.3 serving rebuild — checklist at
   `scripts/serving_rebuild_1_3_checklist.py` (no activate).
3. Reserve=8 scratch when meridian_test is reachable.
4. ~~Edge-fraction ALT settled counts~~ done (`alt_settled_sum` ≈36k / 8).
5. ADR-0018 owner acceptance.
6. Actual PITR drill + TLS handshake evidence.
7. Tile serving rebuild under 1.3 (safe env).
8. GPU timing beyond draw-budget CPU estimate.
9. ADR-0017 owner review.
10. Cross-host acquire leases / distributed rate counters.
11. Wire edge ALT into offline router opt-in (still research).
12. Policy-driven rate tables from Python into Go worker.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
