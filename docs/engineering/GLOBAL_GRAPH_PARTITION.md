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

## Cross-cut OD sample (2026-12-13)

`benchmarks/de_partition_crosscut_routes.py` (Python Digraph over MRGBIN01):

| Kind | OD nodes | Cost (m) | elapsed_s |
| --- | --- | --- | --- |
| same (Q0) | 3500→3634 | 96.7 | 0.001 |
| cross (Q0→Q1) | 3500→115308 | 33701.7 | 0.047 |

Graph load 0.29 s. Stretch ratio is **not** a cut penalty (ODs differ in
length). Next: compare full-graph vs partition-stitched routing on the
**same** OD with a border protocol — still open.

## Next measured steps

1. ~~Partition DE into 4 geographic quadrants; measure border edges.~~ done.
2. ~~Sample cross- vs same-quadrant OD costs on full graph.~~ done (illustrative).
3. ~~Same-OD full vs stitched partition protocol~~ — done (2026-12-13):
   border-overlay contraction; DE sample **equal=10 / worse=0 / better=0 /
   missing=2** (NE sparse); see `de_partition_stitch_parity_2026-12-13.json`.
4. ~~Propose ADR for partition artefact layout~~ — ADR-0018 **proposed**.
5. Local DE overlay publish: `de_partition_overlay_publish.py --publish`
   → MRGOVL01 sha `7e405fef…` (~807 KiB, 24024 arcs) in local ArchiveStore
   (not committed).
