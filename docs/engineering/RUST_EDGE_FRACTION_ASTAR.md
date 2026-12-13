# Rust edge-fraction routing — status

**Status:** FIRST SLICE LANDED in `edge_route.rs` (distance + fastest +
bearing-aware restrictions). Full A* with ALT bound still PROPOSED.

**Parity target:** `meridian.routing.engine.RoutingGraph.route` on synthetic
grid + DE package samples.

## Landed

1. Directed arc list from package edges (`oneway`, length_m, optional speed→cost).
2. Start/goal as edge-fraction queries.
3. Heap seeded from start-edge exits; goal test on goal-edge fractions.
4. Same-edge shortcut; turn penalties; bearing `turn_kind` parity.
5. Node Digraph helpers: uni Dijkstra, bidirectional Dijkstra, ALT research
   (`alt.rs`, `engine::route_nodes_*`) — **not** yet wired into edge-fraction.

## Still open

- Replace/augment haversine heuristic with ALT lower bounds on edge-fraction.
- DE-scale ALT preprocess wall time / RSS / expansion reduction evidence.
- Alternatives / map-match / isochrone remain Python.

## Acceptance (edge-fraction)

- Synthetic grid: distance/cost within 1e-6 of Python for ≥20 OD pairs.
- DE package: distance within 0.1% or 25 m of Python offline for corridor ODs.
- Bench: in-process Rust faster than Python offline (excluding load).

See also: `ALT_LANDMARKS.md`, `LANGUAGE_MIGRATION_LEDGER.md`.
