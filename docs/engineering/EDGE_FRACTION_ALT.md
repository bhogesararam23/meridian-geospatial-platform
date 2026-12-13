# Edge-fraction routing + ALT — research note

**Status:** design / not wired.  
**Depends on:** `edge_route.rs` (edge-fraction Dijkstra), `alt.rs` (node ALT),
DE ALT evidence (`de_alt_mrgbin_2026-12-13.json`).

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

## Next implementation slice

1. Extract goal-entry residual helper from `route_objective_detailed`.
2. Add opt-in `route_objective_alt(...)` behind a research flag.
3. Parity tests on synthetic + DE samples.
4. Only then consider default changes.
