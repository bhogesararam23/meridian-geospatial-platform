# Global partitioned road graph — research note

**Status:** RESEARCH / not implemented. No fake global coverage.

## Motivation

Delaware-scale mrgbin (~168k nodes) fits in memory. Continental / global
graphs will not. Partitioning must preserve:

- Directionality completeness (unknown ≠ asserted bidirectional).
- Turn restrictions that cross partition boundaries (cut edges).
- Content-addressed artifact identity per partition + overlay.
- Licence domains (TIGER vs evaluation-only OSM isolation).

## Candidates (evaluate before choosing)

| Approach | Pros | Cons |
| --- | --- | --- |
| Admin-boundary tiles (state/county) | Aligns with TIGER admission | Awkward cross-border routes |
| Mercator XYZ cells | Matches coverage/tile cells | Cuts dense urban graphs unevenly |
| METIS / KaHIP on undirected dual | Balanced cuts | Needs stable node ids; licence check |
| Hierarchical CH / CRP overlays | Query speed | Rebuild cost; profile baking |

## Meridian constraints

- Do not invent directionality when stitching partitions.
- MRGBIN01 remains the per-partition binary until MRGBIN02 is justified.
- Catalogue registration should list partition set + overlay digest.
- Cross-partition routing needs a measured border-node protocol — not
  designed here.

## DE evidence (2026-12-13)

Local `de_active.mrgbin` + `.nodes.json` via
`benchmarks/de_quadrant_partition.py`:

| Metric | Value |
| --- | --- |
| Nodes | 167,746 |
| Edges | 334,879 |
| Mid lon/lat | −75.419 / 39.145 |
| Quadrant node counts | 56578, 52362, 58730, **76** (NE) |
| Border edges | 262 |
| Border fraction | **0.00078** |

NE is tiny because Delaware’s bbox midpoint sits east of most land.
Border cut is extremely sparse — geographic midlines are promising for
DE-scale experiments. Cross-cut route detours still unmeasured.

## Next measured steps

1. ~~Partition DE into 4 geographic quadrants; measure border edges.~~ done.
2. Route OD pairs that cross the cut; quantify detour vs full graph.
3. Only then propose an ADR for partition artefact layout.
