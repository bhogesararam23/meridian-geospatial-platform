# Target architecture

**Status:** PROPOSED target. Distinct from CURRENT (`docs/current/ARCHITECTURE.md`).  
**Companions:** [LANGUAGE_STRATEGY.md](LANGUAGE_STRATEGY.md), [COMPONENT_BOUNDARIES.md](COMPONENT_BOUNDARIES.md), [DATA_AND_COMPUTE_FLOWS.md](DATA_AND_COMPUTE_FLOWS.md).

## Purpose

Describe the architecture Meridian should converge to: globally scalable geospatial infrastructure with strong provenance, content-addressed artifacts, and language boundaries chosen by evidence.

This is not a rewrite mandate. Migration is incremental and recorded in `docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`.

## CURRENT vs TARGET vs MIGRATION

| State | Meaning | Authoritative docs |
| --- | --- | --- |
| CURRENT | What runs on `main` today | `docs/current/*`, `ENGINEERING_STATE.md` |
| TARGET | Intended architecture | this file + LANGUAGE_STRATEGY |
| MIGRATION | How we move | TECHNOLOGY_EVOLUTION + LANGUAGE_MIGRATION_LEDGER |

## Target planes (unchanged split, stronger contracts)

```mermaid
flowchart TB
  subgraph sources [Source plane]
    cards[Dataset cards]
    archive[Immutable archive]
  end
  subgraph ops [Operations plane]
    acquire[Acquisition workers]
    extract[Extract adapters]
    wf[Workflow orchestrator]
  end
  subgraph foundation [Foundation plane]
    pg[(PostGIS canonical)]
    cas[Content-addressed object store]
  end
  subgraph compute [Compute plane]
    spatial[Spatial kernels]
    tiles[Tile engine]
    graph[Road graph engine]
    raster[Raster engine]
  end
  subgraph edge [Edge plane]
    gw[API gateway]
    search[Search service]
    route[Routing service]
    tileapi[Tile service]
    web[Web renderer]
  end
  cards --> acquire --> archive
  archive --> extract --> pg
  wf --> acquire
  wf --> extract
  pg --> compute
  compute --> cas
  cas --> edge
  pg --> edge
```

## Target properties

1. **Global coverage capability** — region packages, partitioned graphs, hierarchical spatial indexes; not one monolithic in-memory world graph.
2. **Content-addressed derived products** — releases, tilesets, routing packages, search indexes addressed by digest; Postgres holds catalogues and canonical truth, not opaque multi-gigabyte JSONB blobs.
3. **Independently deployable services** — gateway, search, tiles, routing, raster, workers; contracts over shared library imports across process boundaries.
4. **Provenance and licence isolation** — OSM remains evaluation-only / quarantined (ADR-0008); every derived artifact carries licence domain metadata.
5. **Horizontal workers** — acquisition and heavy encode jobs scale out; orchestrator remains durable (SKIP LOCKED workflow engine unless an ADR replaces it).
6. **Compute language boundaries** — Rust for hot geospatial kernels; Go for cloud workers where justified; Python retained for orchestration and policy; TypeScript for the browser map ([LANGUAGE_STRATEGY.md](LANGUAGE_STRATEGY.md)).
7. **Local reproducibility** — every distributed component has a single-node path without Kafka/NATS required for development.

## Component target sketch

| Component | CURRENT | TARGET |
| --- | --- | --- |
| Canonical store | Postgres + PostGIS | Same; partitioning and connection pooling hardened |
| Object store | LocalStore + S3 | Same contract; keys remain content-addressed |
| Routing serve path | Edge rows in Postgres (+ optional offline file) | Generation catalogue + content-addressed `.mrgpkg` (key in `stats.package`); online path may keep PostGIS snap until parity proven |
| Tile build | Python partition/assemble (BUILD 1.3 canonical props; spool byte-identity fix) | Python orchestration + Rust encode workers (dual-run research) |
| Search | Python ranker + generations; analytic `radius_bbox` prefilters | Keep Python (haversine FFI deferred after ranking share probe) |
| Native kernels | Opt-in Rust `meridian-geo` + Go acquire **0.1.4** | Expand dual-run; FFI only when profiled |
| Gateway | FastAPI + Postgres rate limits + optional reserve batches | Keep façade; Redis still deferred |
| Renderer | Custom WebGL2 TypeScript | Keep; optional WASM for CPU prep |
| Desktop | None | Evaluate Tauri only if offline product requirement is accepted |

## Migration boundaries

Stable interfaces preferred, in order:

1. Content-addressed files + catalogue rows (already used for releases/tiles/routing packages).
2. HTTP JSON `/v1` (public).
3. gRPC/Protobuf for internal worker protocols (proposed when a second language service appears).
4. C ABI / WASM only for in-process kernels with tight latency budgets.

## What must not change without ADR

- OSM licence isolation and evaluation-only enforcement.
- Single-active routing generation semantics.
- Content-addressed immutability of published artifacts.
- Refusal to invent a root software licence without owners.
- Scratch-database rules for destructive tests.

## Near-term target milestones

1. Delaware routing generations publish `stats.package` store key — **landed** (DE artifact).
2. Optional package serve path + optional Rust mrgbin search — **landed** (env flags; default Python/PostGIS).
3. Language strategy remains PROPOSED; Rust/Go kernels have measured parity — ADR still optional.
4. Gateway rate-limit reserve batches — **landed** (`MERIDIAN_RATELIMIT_RESERVE`, default 1).
5. COMPONENT_BOUNDARIES / DATA_AND_COMPUTE_FLOWS kept consistent with CURRENT landings.
6. Spool tileset rebuild under BUILD 1.3 + archive compare — **not activated**.
7. Turn-restriction sidecar + graph connectivity QC — **landed** (research/opt-in).
8. Sphere kernel suite + ADR-0017 (Earth radii) **proposed** — dual R retained until owner acceptance.
9. Go CAS `verify_blob` — **landed** (acquire 0.1.4).
