# Rust edge-fraction A* — design (PROPOSED)

**Status:** PROPOSED. Not implemented.  
**Parity target:** `meridian.routing.engine.RoutingGraph.route` on synthetic grid + DE package samples.

## Problem

Node Dijkstra in `meridian-geo` is insufficient for Meridian routing: endpoints snap mid-edge with a geodesic fraction along canonical geometry. Python A* seeds exit nodes with remaining cost and terminates into goal-edge fractions.

## Approach

1. Build directed arc list from package edges (`oneway`, length_m, optional speed→cost).
2. Accept start/goal as `{edge_id, fraction, point}` matching Python.
3. Seed heap with remaining cost to exit node(s) of the start edge.
4. Goal test when expanding onto the goal edge with compatible direction/fraction.
5. Same-edge shortcut when start and goal share an edge.

## Acceptance

- Synthetic grid: distance/cost within 1e-6 of Python for ≥20 OD pairs (node and mid-edge).
- DE package: distance within 0.1% or 25 m of Python offline route for the six OD pairs in `route_parity_matrix_de_2026-12-13.json`.
- Bench: in-process Rust faster than Python offline route on the same package (excluding load).

## Non-goals (first slice)

- Turn restrictions.
- Alternatives.
- Map-match / isochrone.
