# Engineering state

**Updated:** 2026-12-13 (Campaign 02 continuation).

**Branch:** `main` = `origin/main`.

**HEAD:** verify with `git rev-parse HEAD` (~119 commits since `ac03957`).

**CI:** Confirm latest HEAD. Do not re-audit.

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.16** local).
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
- **DE edge-fraction ALT + f-prune:** cost equal 8/8; query wall **~0.05×** Dijkstra; settled ≈36k/8.
- No fake global graph coverage; DE border **0.078%**; stitch equal=10; MRGOVL01 local `7e405fef…`.
- Lab registry native ALT entries must stay **optional** (no binary in Canonical CI).
- meridian_test probe can hang — do not block campaign on unreachable PG.

## Recently verified (Campaign 02)

- CI gate; directionality + uncertainty; GC + overlay protect; MRGOVL01 lifecycle.
- Go **0.1.16** policy `--rate-table` + Python `rate_policy` + file leases.
- Edge ALT wired into `edge-route-bin-server` + `MERIDIAN_RUST_ROUTER_ALT`.
- Accessibility / terrain / multimodal / map-match QC research helpers.
- Catalogue retire / pin / audit; coverage freshness report.
- Renderer draw-budget; lab 19 entries; 1.3 serving rebuild checklist (dry).

## Active next (15)

1. Confirm Actions green on latest HEAD (incl. Native Go 0.1.16).
2. Owner 1.3 serving rebuild via checklist + pilot **55432** (no activate).
3. Reserve=8 scratch when meridian_test is reachable (probe hung this segment).
4. ADR-0018 owner acceptance.
5. Actual PITR drill + TLS handshake evidence.
6. GPU timing beyond draw-budget CPU estimate.
7. ADR-0017 owner review.
8. Cross-host acquire leases / distributed rate counters.
9. Persist ALT landmark tables as optional graph sidecars.
10. Soft-mode attribute inventory (no OSM product merge).
11. Windowed COG / raster workflow evidence vs GDAL.
12. Visual regression harness for renderer.
13. LICENSE blocked.
14. Do not activate spool / LICENSE / production flags.
15. Keep discovering integrated subsystems.
