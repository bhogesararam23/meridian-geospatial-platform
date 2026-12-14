# ADR-0018 — Partitioned road-graph artefacts and border-overlay stitch

- **Status:** proposed
- **Date:** 2026-12-13
- **Decision owner:** Meridian architecture (Campaign 02)
- **Related tasks:** GEO-C02 / #135 (Campaign 02 road-graph infrastructure); `GLOBAL_GRAPH_PARTITION.md`; ADR-0005 (cells) is orthogonal

## Context

Delaware-scale MRGBIN01 (~168k nodes) fits in memory. Continental / global
road graphs will not. Campaign 02 measured geographic quadrant cuts on DE:

| Evidence | Result |
| --- | --- |
| Border fraction | 0.078% (262 undirected cut edges → 524 directed after both-ways expansion) |
| Same-OD stitch vs full Dijkstra | equal=10 / worse=0 / better=0 / missing=2 (NE sparse) |
| Protocol | Border overlay = cross edges + intra-partition border shortest paths |

Without a recorded artefact layout, partition work risks inventing ad-hoc
binaries or silently merging licence domains.

## Requirements and constraints

- Preserve directionality completeness (`unknown` ≠ asserted bidirectional).
- Preserve licence domains (TIGER vs evaluation-only OSM isolation).
- MRGBIN01 remains the per-partition binary until MRGBIN02 is justified.
- Content-addressed publication via existing archive/catalogue paths.
- Cross-partition routing must match full-graph costs on reachable ODs
  under the chosen stitch protocol (measured, not assumed).
- Do not invent directionality when stitching.

## Options considered

### Option A — Geographic midlines / admin tiles + border overlay
Per-partition MRGBIN01 + nodes sidecar; catalogue lists partition set
digest + overlay digest; stitch via contracted border graph.
Advantages: aligns with DE evidence; simple cuts; low border fraction.
Disadvantages: uneven partitions (DE NE was 76 nodes); admin borders may
cut dense metros poorly.

### Option B — METIS / KaHIP balanced cuts
Advantages: balanced node counts.
Disadvantages: licence/tooling check; unstable node ids if re-cut;
harder human reasoning; not measured on Meridian data yet.

### Option C — Hierarchical CH / CRP overlays only (no geographic split)
Advantages: query speed without multi-file stitch.
Disadvantages: full-graph residency or heavy preprocessing; does not
solve artefact size / download locality alone.

## Decision

**Proposed (not binding until owner acceptance):**

1. Adopt **Option A** for the next research and packaging iteration:
   geographic (or admin) partitions as MRGBIN01 artefacts, plus a
   content-addressed **border-overlay** artefact derived from measured
   border nodes/edges and intra-partition border shortest paths.
2. Catalogue registration must list the partition-set digest and overlay
   digest together; GC protect sets must cover both.
3. Do **not** introduce MRGBIN02 solely for partitioning.
4. Options B/C remain open for later measurement; CH/CRP may compose
   *within* partitions without replacing the artefact layout.

## Rationale

DE evidence shows geographic midlines yield a sparse cut and that the
border-overlay stitch recovered full Dijkstra costs on all reachable
sampled ODs. That is enough to propose a packaging contract; it is not
enough to accept a planet-wide cut scheme (ADR-0005 still governs cells).

## Consequences

- Positive: clear artefact identity; stitch protocol is testable; avoids
  fake global monolithic graphs.
- Trade-offs: overlay preprocess cost grows with border-node count;
  uneven geographic partitions need guardrails (min node count / merge).
- Migration/compatibility: existing single-file DE packages remain valid
  as a one-partition set.
- Security/licensing/operations: overlay must not copy evaluation-only
  attributes into open-domain partitions.

## Validation plan

1. Keep `de_partition_stitch_parity` green on refreshed DE packages.
2. Measure overlay build time and size vs full graph.
3. Draft catalogue schema fields before any production multi-partition
   publish.
4. Owner acceptance flips status to **accepted**.

## Revisit conditions

- Stitch worse-than-full on a representative OD set after directionality
  sources improve.
- Border fraction > ~2% on target regions → re-evaluate METIS / hierarchy.
- MRGBIN02 justified by unrelated requirements (turn tables, spatial
  index blocks) — partition layout may then ride along.
