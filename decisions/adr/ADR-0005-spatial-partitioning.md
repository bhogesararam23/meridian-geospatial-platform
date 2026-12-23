# ADR-0005 — Global spatial partitioning and indexing scheme

- **Status:** deferred
- **Scope:** candidate-generation blocking decided (equirectangular grid baseline retained; M3/GEO-0005 benchmark evidence below); physical table partitioning / Parquet layout deferred pending planet-scale prototype
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; feeds M2 schema freeze; research basis in GLOBAL_GEOMETRY_AND_CRS.md §4

## Context

At planet scale, a single global GiST index on canonical geometry becomes a write bottleneck and memory burden. Spatial partitioning (derived grid-cell keys) shapes every index, query plan, tile job, and analytics export. This is the most consequential early physical-design decision and must be prototyped before the M2 schema freezes.

## Requirements and constraints

- Even-ish cell areas globally; correct at poles and antimeridian; hierarchical (for multi-scale blocking and rollups); ecosystem support (PostGIS extension, Parquet partitioning, tile pipelines); stable IDs (re-partitioning a planet-scale table is very costly).

## Options considered

### Option A — H3 (Uber, Apache-2.0)
Icosahedron + inverse gnomonic; 16 resolutions; aperture-7 (~7× area reduction/level); PostGIS `h3` extension exists; BigQuery/dbt/Snowflake integrations; cell areas vary ~2×; exactly 12 pentagons/resolution (topology code must not assume hexagons).

### Option B — S2 (Google, Apache-2.0)
Cube-face decomposition; 64-bit cell IDs with Hilbert-curve ordering (excellent range scans); edges <180°; native pole handling; C++/Rust/Go/Java/Python libraries; weaker SQL-native integration than H3.

### Option C — Regular lat/lon grid or geohash
Simple, but cells degenerate near poles, have unequal area, and poor antimeridian adjacency — rejected for canonical partitioning (acceptable only for coarse ad-hoc bucketing).

## Decision

**Deferred with binding evaluation criteria.** Before M2 schema freeze, prototype both H3 and S2:

1. Build candidate-generation blocking for entity matching (roads/POIs/boundaries) — measure recall vs candidate-count.
2. Partition a synthetic planet-scale PostGIS table; measure index build time, write amplification, query latency for representative workloads (bbox search, nearest-neighbour, tile generation scan).
3. Verify ecosystem support for chosen encoding in Parquet partitioning and tile pipelines.
4. Decide single scheme vs dual-index transition (dual indexing costs storage/write overhead; prefer single).

## Rationale

Both A and B satisfy the hard requirements; the differentiator is ecosystem fit and measured performance, which cannot be settled by reasoning alone. Fixing evaluation criteria now prevents the decision being made by fashion.

## Consequences
- Positive: explicit, evidence-based choice; avoids irreversible partition regret.
- Trade-offs: two prototypes cost M2-prep time; dual-write transition if the choice changes post-launch is expensive — bias toward deciding early.
- Migration/compatibility: partition keys become part of the physical schema and Parquet layout — treat as semi-permanent.
- Security/licensing/operations: both Apache-2.0; no licence concerns.

## Validation plan

As listed in Decision §criteria; results recorded in task work log / new ADR superseding this one.

## Revisit conditions

- A successor grid system or a dominant ecosystem shift (e.g., H3/S2 merger) — unlikely but monitored.
- Prototype results contradict both options → evaluate Option C variants or custom icosahedral scheme.

## M3 evidence (GEO-0005, benchmark `benchmarks/bench_blocking.py`)

Prototype run on 2,835 synthetic items (2,435 points incl. dense clusters,
antimeridian/polar edge cases; 400 elongated/polygon bboxes),
recall measured at 2 km against brute-force haversine near-pairs
(n=3,476 sampled pairs). Raw results: `benchmarks/results/blocking_bench.json`.

| method | build s | cell entries | candidate pairs | recall@2km |
|---|---|---|---|---|
| grid 0.25° | 0.013 | 45,454 | 15,138 | 0.945 |
| grid 1° | 0.004 | 6,794 | 28,903 | 0.9997 |
| grid 4° | 0.001 | 3,430 | 42,856 | 1.000 |
| H3 res 7, k=1 | 0.252 | 40,930 | 14,487 | 1.000 |
| H3 res 8, k=1 | 0.057 | 41,097 | 14,138 | 0.9994 |
| H3 res 9, k=1 | 0.053 | 41,155 | 9,138 | 0.639 |
| S2 level 13 | 0.310 | 29,341 | 14,108 | 0.995 |
| S2 level 15 | 0.309 | 29,402 | 5,963 | 0.432 |

Findings:

1. **Resolution must match the candidate radius.** H3 res 9 / S2 level 15
   fall below the 2 km radius and lose recall (0.64 / 0.43) — cell
   diameter smaller than the search radius without sufficient k-neighbor
   expansion breaks recall. k=1 neighbor expansion is mandatory at
   fine resolutions.
2. **H3 res 7 ≈ 2× fewer candidate pairs than grid 1° at equal recall
   (1.0), but ~60× slower index build** in pure Python (0.25 s vs 0.004 s
   for ~2.8k items). At DB scale the grid keys are computed in SQL
   (cheap); H3 requires the PostGIS h3 extension or app-side computation.
3. **S2 via s2sphere (pure Python) is ~5× slower to build than H3** and
   shows the same resolution sensitivity. The C++/Go S2 libraries would
   close this gap but add a native dependency.
4. Pentagon/antimeridian/polar fixtures produced no crashes or recall
   anomalies for any method (grid cells wrap correctly at the dateline;
   H3/S2 handle poles natively).

**Decision (candidate-generation blocking):** retain the equirectangular
grid baseline for `MatchEngine` — at Meridian's current scale its recall
is indistinguishable from H3 res 7 (0.9997 vs 1.000) with far lower
operational complexity, and it is computed inside PostGIS without new
dependencies. H3 remains the preferred upgrade path if candidate volume
or index build cost becomes measurable in production workloads.

**Still deferred:** physical table partitioning / Parquet layout (ADR
criterion §2) — not exercised by this benchmark; requires a
planet-scale PostGIS prototype before M2+ schema freeze.
