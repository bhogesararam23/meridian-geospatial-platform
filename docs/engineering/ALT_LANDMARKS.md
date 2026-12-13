# ALT landmarks — research slice

**Status:** research / not production-wired.  
**Code:** `native/rust/meridian-geo/src/alt.rs`  
**Survey basis:** Bast et al., *Route Planning in Transportation Networks* (arXiv:1504.05140); Valhalla bidirectional A* for comparison context.

## What landed

- Greedy maximin landmark selection on Dijkstra distances from a seed.
- Forward distance tables `dist_from[landmark][node]`.
- Admissible lower bound `max_L |d(L,s) − d(L,t)|`.
- A* using that bound with Dijkstra cost parity on a directed grid.

## Non-goals (this slice)

- Reverse (to-landmark) tables.
- Edge-fraction seeding / goal tests.
- Contraction hierarchies / CRP.
- Production router wire-up or DE-scale benches (deferred until measured).

## Next evidence needed

1. Landmark preprocess wall time + RSS on DE mrgbin (~168k nodes).
2. Query expansion reduction vs unidirectional Dijkstra / bidirectional Dijkstra.
3. Whether edge-fraction Python parity still holds if ALT replaces the haversine heuristic.
