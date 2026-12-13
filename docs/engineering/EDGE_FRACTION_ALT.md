# Edge-fraction routing + ALT — research note

**Status:** research implementation landed (opt-in; not production default).  
**Depends on:** `edge_route.rs` (edge-fraction Dijkstra + `route_objective_alt`),
`alt.rs` (node ALT), DE ALT evidence (`de_alt_mrgbin_2026-12-13.json`).

## Problem

Production-shaped queries are **edge + fraction** snaps, not pure node IDs.
Node ALT lower bounds are admissible between nodes. Replacing the (implicit
zero) heuristic inside edge-fraction search with ALT requires:

1. Shared node index space between `EdgeGraph` and `Digraph`/`AltTable`.
2. Seeding exits from the start edge still correct under A*.
3. Goal test still accounts for remaining fraction into the goal edge.
4. Parity with Python `RoutingGraph.route` (distance objective) and with
   plain edge-fraction Dijkstra costs.

## Proposed approach

1. Build `AltTable` on `Digraph::from_edge_graph(&edge_graph)`.
2. During node expansion in `route_objective_detailed`, set
   `f = g + alt.lower_bound(node, goal_anchor)` where `goal_anchor` is the
   nearer goal-edge endpoint under remaining fraction (conservative:
   `min(lb(node, ge.from), lb(node, ge.to))` is **not** always admissible —
   prefer a single fixed goal node that the Dijkstra phase must reach, then
   add the residual goal-edge cost outside the heuristic).
3. Keep Dijkstra residual goal attachment identical to today's code.
4. Differential tests: same OD edge/frac pairs → identical costs; measure
   settled-node reduction on DE.

## Non-goals (this note)

- Turn penalties inside ALT (fastest objective stays Dijkstra until measured).
- Bidirectional edge-fraction search.
- Shipping ALT as the offline default.

## Evidence already in hand

- Node ALT on DE: cost parity 8/8, settled ≈0.16× uni.
- Edge-fraction Rust↔Python parity suites exist for Dijkstra path.

## Landed (2026-12-13)

- `EdgeGraph::route_objective_alt` — Shortest objective only; admissible
  `h(n)=min_e (lb(n,e)+residual(e))` over allowed goal entries.
- Unit test: line graph edge-fraction cost/path matches Dijkstra.
- DE `bench-edge-alt-mrgbin` (8 landmarks, 8 pairs): **cost_equal=8/8**.
  After admissible **f-prune** (`f >= best` stop): query wall ALT
  **~0.03 s** vs Dijkstra **~0.58 s** (~0.05×) — clear research win.
  `alt_settled_sum` ≈ 36k across 8 pairs (instrumented via
  `route_objective_alt_stats`). Preprocess ~0.25 s excluded.
  JSON: `de_edge_alt_mrgbin_2026-12-13.json`.

## Offline wire (2026-12-13)

`edge-route-bin-server --landmarks N` preprocesses `AltTable` at start.
Query JSON may set `"algorithm":"alt"` (Shortest only). Python
`MrgbinRouter` + `MERIDIAN_RUST_ROUTER_ALT=1` prefer ALT when ready.
Default remains Dijkstra / Python offline.

## MRALT01 sidecar (2026-12-13)

`write-alt-mrgbin --graph g.mrgbin --out t.mralt` writes landmark IDs +
`dist_from` tables (`MRALT01\0` LE). Server loads via `--alt-table`
(skips preprocess). Does **not** invent MRGBIN02; MRGBIN01 unchanged.
Env: `MERIDIAN_RUST_ALT_TABLE`.

## Next implementation slice

1. Fastest objective / turn penalties — keep Dijkstra until measured.
2. Catalogue / CAS publish of `.mralt` alongside mrgbin (optional).
3. Only then consider default changes.
