# Opt-in Rust offline router wire — design (PROPOSED)

**Status:** Opt-in landed on `OfflineRoutingService.route` (default still Python).
HTTP gateway not switched.

## Evidence

| Metric (DE 6 OD, shortest) | Python offline | Warm MrgbinRouter |
| --- | --- | --- |
| Mean route | 0.344 s | 0.076 s (~4.5×) |
| Distance Δ | — | 0 m |

Source: `benchmarks/results/rust_router_vs_offline_de_2026-12-13.json`.

## Flags (landed)

| Env | Role |
| --- | --- |
| `MERIDIAN_RUST_ROUTER=1` | Opt-in keep-alive Dijkstra via `.mrgbin` |
| `MERIDIAN_MRGBIN` | Path to MRGBIN01 graph |
| `MERIDIAN_GEO_BIN` | Optional explicit `meridian-geo` binary |
| `MERIDIAN_RUST_ROUTER_ALT=1` | Prefers edge-fraction ALT when Shortest |
| `MERIDIAN_RUST_ROUTER_LANDMARKS` | Landmark count (default 8); preprocess at start |

When set, `OfflineRoutingService.route`:

1. Snap with existing Python `_snap_one` (package index).
2. Call `MrgbinRouter.route` with `pkg_index` + fractions
   (`algorithm=alt` when ALT ready and objective is shortest).
3. Convert Rust `segments` via `path_from_rust_result` → `service.assemble_route`.

Fastest objective and alternatives always stay on Dijkstra / Python paths.

## Non-goals (first wire)

- Replacing PostGIS online snap.
- Turn penalties inside ALT.
- Dropping Python offline path.
- Making ALT the production default.

## Rollback

Unset env vars; process falls back to `RoutingGraph.route`.
