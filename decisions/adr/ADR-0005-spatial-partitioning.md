# ADR-0005 — Global spatial partitioning and indexing scheme

- **Status:** deferred (evaluation criteria fixed here; binding choice before M2 schema freeze)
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
