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

## CLI

`meridian-geo dijkstra` accepts JSON stdin with optional ``mode``:
``uni`` (default), ``bi``, ``alt`` (+ ``landmarks``, ``seed``). Response
includes ``elapsed_s``.

Synthetic grid side=40 (2026-12-13): cost parity with Python (78);
CLI wall ~10 ms dominated by process spawn.

In-process `bench-dijkstra --side 200 --repeats 20` (warmup excluded):

| mode | mean_s | vs uni |
| --- | --- | --- |
| uni | 0.00298 | 1.0× |
| bi | 0.00769 | 0.39× (slower) |
| alt (8 landmarks, preprocess excluded) | 0.00381 | 0.78× |

Bidirectional is slower on this undirected grid. ALT not yet a win —
DE-scale preprocess + expansion counts still required.

## DE mrgbin evidence (2026-12-13)

`meridian-geo bench-alt-mrgbin --graph de_active.mrgbin --landmarks 8 --pairs 8`
(release, in-process; `Oneway::No` → both arcs):

| Metric | Value |
| --- | --- |
| Nodes / edges | 167,746 / 334,879 |
| Preprocess (8 landmarks) | **0.279 s** |
| Cost equal | **8 / 8** |
| Uni settled sum | 402,491 |
| ALT settled sum | 65,623 |
| Settled ratio ALT/uni | **0.163** |
| Settled ratio bi/uni | **0.947** (weak on this OD set) |
| Uni / ALT / bi query sums | see JSON |

On DE road topology ALT is a clear expansion win (unlike the undirected
synthetic grid). Bidirectional settled ≈ uni here — not a substitute for
ALT. Results: `benchmarks/results/de_alt_mrgbin_2026-12-13.json`.

## Next evidence needed

1. ~~Landmark preprocess wall time on DE mrgbin~~ done (~0.23–0.28 s / 8 L).
2. ~~Query expansion reduction vs uni~~ done (~0.16× settled).
3. Whether edge-fraction Python parity still holds if ALT replaces the haversine heuristic.
4. ~~Bidirectional expansion counts on the same DE OD set~~ done (~0.95×).
5. ~~RSS / table residency~~ — `landmark_table_bytes_est` = **10.24 MiB**
   for 8 × 167,746 × 8 B (`de_alt_mrgbin_rss_est_2026-12-13.json`).
