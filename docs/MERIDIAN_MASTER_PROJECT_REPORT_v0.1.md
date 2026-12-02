# MERIDIAN
## Global Geospatial Platform
### Master Project Report, Technical Vision & Autonomous Engineering Handbook

**Version:** 0.1  
**Date:** 2 December 2026  
**Name:** Meridian (working codename; not brand-cleared)  
**Stage:** Foundation research and architecture  
**Status:** Proposed baseline; proposals are not frozen decisions

> **Revision note (2026-12-02, GEO-0001):** the architecture foundation documents referenced throughout this report now exist: `docs/architecture/CANONICAL_GEOGRAPHIC_DATA_MODEL.md`, `docs/architecture/GLOBAL_GEOMETRY_AND_CRS.md`, expanded `docs/architecture/SYSTEM_ARCHITECTURE.md`, `docs/data/DATA_AND_LICENSING_POLICY.md`, `docs/agent-protocol/AUTONOMOUS_DATA_OPERATIONS.md`, `docs/quality/QUALITY_AND_TESTING.md`, `docs/research/COMPETITOR_AND_OPEN_SOURCE_RESEARCH.md` (+ `docs/research/memos/`), and ADR-0001…0010 under `decisions/adr/`. This report's text is unchanged; where it says "candidate" or "open decision", consult the ADRs for current status.

---

# 1. Executive summary

Meridian is an independent, open-core global geospatial platform intended to become a complete mapping provider. It is not a TravelIntel feature, a thin layer over Google Maps, or simply a new interface for OpenStreetMap. It aims to build and operate its own geographic data foundation, autonomous data operations, map renderer, tile infrastructure, geocoding, geographic search, routing, navigation, developer APIs, SDKs, downloadable datasets, and public map products.

The platform will acquire eligible geographic data from government institutions, independent GIS creators, researchers, community projects, and other lawful sources. It will preserve source lineage, licence constraints, history, identity relationships, and uncertainty. Autonomous agents will discover, inspect, acquire, extract, normalize, reconcile, enrich, and verify data through controlled workflows. Deterministic checks complement AI analysis. No feature becomes verified merely because an agent says it is true.

The project must support development through many different AI agents and models, including agents with limited context windows, limited free usage, or different tool capabilities. Therefore, no essential knowledge may exist only in one agent's memory. The repository, task packets, decisions, tests, commits, and handoff files are the durable source of truth.

The first engineering priority is the **Global Geographic Data Foundation**. The first milestone should prove that permitted public datasets can be acquired, archived, normalized, reconciled, versioned, quality-checked, and published with traceable provenance. The renderer and map interface follow stable data contracts.

# 2. Name, folder, repository, and report

**Working name:** Meridian. This is a codename, not a cleared brand. Check existing projects, trademarks, domains, package namespaces, and repository-name availability before public launch.

**Local folder:** `meridian-geospatial-platform/`

**GitHub repository:** `meridian-geospatial-platform`

**Master report:** `docs/MERIDIAN_MASTER_PROJECT_REPORT_v0.1.md`

**Report title:** *Meridian — Global Geospatial Platform: Master Project Report, Technical Vision & Autonomous Engineering Handbook.*

A public repository without a software licence does not automatically grant reuse rights. Decide and add a code licence before inviting broad reuse. Do not assume the software licence also licenses the geographic datasets.

# 3. Vision and mission

## Vision

Make dependable, transparent, extensible geographic infrastructure accessible to people, developers, researchers, public institutions, and businesses worldwide.

## Mission

Build an independent mapping ecosystem that maintains a continuously improving global representation of geographic features, exposes provenance and data quality, develops its own geospatial engines and services, supports open standards and self-hosting, and publishes software and data under clearly defined licences.

## Competitive ambition

The ambition is to become a credible alternative maps provider. Superiority is a hypothesis to prove, not a marketing claim. Benchmark against Google Maps, Apple Maps, HERE, TomTom, Mapbox, ArcGIS, OpenStreetMap-based products, Overture Maps, and relevant specialist engines.

Possible differentiators:
- Attribute-level provenance and historical records.
- Explicit uncertainty and independently assessed quality.
- Broad acquisition of official, independent GIS, research, and community datasets.
- Better source reconciliation and geographic change detection.
- Autonomous maintenance with deterministic quality controls.
- Independently developed rendering, geocoding, search, routing, and navigation.
- Open, documented, portable data products and developer interfaces.
- Self-hostability and no mandatory proprietary mapping or hosted-AI runtime API.

Prove these through coverage, accuracy, freshness, route validity, latency, reliability, and developer adoption metrics.

# 4. Product surfaces

## 4.1 Public mapping product
Web, mobile, and eventually desktop applications for map viewing, geographic discovery, search, directions, navigation, layers, and offline use.

## 4.2 Developer mapping platform
APIs, SDKs, tiles and styles, forward/reverse geocoding, place search, autocomplete, routing, route matrices, isochrones, map matching, elevation/spatial data access, downloadable datasets, and self-hosted options.

## 4.3 Geographic data infrastructure
Source registry, discovery, rights and provenance, immutable archives, canonical entities, geometry/attribute history, identity resolution, observations, relationships, verification, quality assessment, reproducible publication, and update distribution.

The data infrastructure must be useful even if nobody uses the public map interface.

# 5. Agreed strategy

| Area | Direction | Qualification |
|---|---|---|
| Geography | Global | Global architecture first; verified coverage grows progressively |
| Data | Hybrid | Official, independent GIS, research, community, and eligible open sources |
| OSM | Isolated | Separate lineage/licensing domain; controlled interoperability |
| Identity | Hybrid | Our internal IDs plus retained source IDs and mappings |
| Verification | Autonomous hybrid | Independent agents, source evidence, deterministic checks |
| Ontology | All-geography | Model all major domains; phase collection and implementation |
| Openness | Open-core | Software, data, and hosted services have separate rights models |
| Operations | Autonomous | No routine human record-by-record approval; unresolved issues quarantined |
| Runtime | Independent | No mandatory proprietary mapping, routing, geocoding, or hosted-AI APIs |
| Engines | Own over time | Use compatible open-source libraries and standards where sensible |
| Development | Agent-agnostic | Agents can be switched without losing durable context or gates |

# 6. Architecture

Five planes:

1. **Source ecosystem:** government, national mapping authorities, independent GIS, research, community, remote sensing, and eligible open datasets.
2. **Autonomous operations:** discovery, source profiling, rights assessment, acquisition, extraction, normalization, identity resolution, reconciliation, enrichment, verification, and publication.
3. **Geographic data foundation:** source registry, immutable archive, source records, canonical entities, geometry versions, assertions, observations, relationships, change events, quality assessments, and publication manifests.
4. **Geospatial engines:** rendering, tiles, geometry/topology, CRS transforms, geocoding, search, routing, map matching, navigation, spatial analysis, raster processing, and distribution.
5. **Public products:** web/mobile/desktop maps, developer APIs, SDKs, hosted services, downloads, and self-hosted deployments.

The ingestion system does not own canonical truth. The renderer does not own geographic facts. The routing engine does not rewrite the road database. Engines consume pinned, versioned geographic releases.

# 7. Geographic data model

Distinguish:
- **Entity:** persistent internal identity of a real-world feature.
- **Representation:** versioned geometry and structured attributes.
- **Source record:** original feature/row in an external dataset.
- **Assertion:** source-attributed claim about an entity or attribute.
- **Observation:** evidence captured at a time using a recorded method.
- **Relationship:** typed connection between entities.
- **Change event:** transition with reason, evidence, actor/tool, and time.
- **Quality assessment:** attribute- or geometry-level assessment.
- **Publication manifest:** exact sources, transformations, versions, rights, and quality in a release.

## Identity

Use opaque internal identifiers; UUIDv7 is a candidate, not frozen. Preserve external IDs in a source mapping. Matching is not merging. Support `same_as`, `possibly_same_as`, `overlaps`, `part_of`, `replaces`, `split_from`, and `merged_into`, with evidence and history.

Feature-specific lifecycle rules matter. Renaming, reconstruction, demolition, splitting, and merging do not have identical identity semantics.

## Time

Evaluate bitemporal representation:
- Valid time: when a claim was true in the real world.
- Transaction time: when the platform stored or changed the claim.

## Initial feature classes for schema validation

1. Country and administrative boundary.
2. Settlement.
3. Road.
4. Building.
5. River and water body.
6. Point of interest.

These exercise points, lines, polygons, names, hierarchy, relationships, addresses, geometry versions, source conflicts, and temporal changes.

# 8. Data strategy and ownership

## Source categories

Official, independent GIS, research, community, derived, and remote-sensing sources should have explicit classifications. Independent creators can provide excellent local datasets, but creator, upstream lineage, licence, and evidence still require assessment.

## Source registry

Capture publisher/creator, source location, title, topic, coverage, format/schema, CRS where known, release/version, acquisition time, checksums, update pattern, licence evidence, attribution, modification/redistribution rights, upstream lineage, quality notes, and admission status.

## Rights policy

Publicly accessible does not mean public domain. Unknown or ambiguous reuse rights mean quarantine. Software, database, dataset, model, and service licences are separate.

Keep OSM-derived data separately traceable and governed by applicable ODbL requirements. Separate tables or object stores are useful controls but do not automatically resolve derivative/collective database questions. Cross-domain transformations and publications require documented rights analysis.

## Data moat

The moat is not simply possessing public records. It is the capability to reconcile, verify, update, version, explain, and distribute geographic information better over time. Measure coverage, completeness, accuracy, freshness, provenance, change detection, duplicate rates, identity errors, and unresolved conflicts by region and feature class.

# 9. Autonomous data operations

Production agents should be self-hosted as the target operating model, not dependent on hosted AI APIs. Potential roles:
- Discovery and source intelligence.
- Rights and licence classification.
- Acquisition and file integrity.
- Extraction and schema mapping.
- Normalization and identity matching.
- Research and enrichment.
- Independent verification and adversarial review.
- Geospatial/semantic/temporal quality.
- Release publication and monitoring.

Agents produce evidence-bearing proposals. Immutable source archives cannot be overwritten. Canonical changes pass through rights checks, deterministic validators, independent evidence checks, and release policy. Outcomes: accept, reject, retry, or quarantine. Agents do not invent facts or permissions.

## Two agent environments

- **Development agents:** free/limited-use agents used by the builder for research, planning, coding, review, and tests. They may be switched between providers at any time.
- **Production data agents:** self-hosted agents operating the platform's data pipeline. They should not require paid hosted AI APIs.

These environments have different requirements and must not be conflated.

# 10. Agent-independent engineering system

## Durable memory

The repository is the source of truth. Every agent reads `AGENTS.md`, `PROJECT_STATUS.md`, the task packet, relevant architecture/ADR files, relevant code/tests, and the task-specific `HANDOFF.md`. If a tool does not auto-load `AGENTS.md`, instruct it to read the file. Provider-specific instruction files should be thin adapters, not conflicting copies.

## Mandatory task lifecycle

1. Orient: read instructions/status/task/ADRs/handoff; inspect branch and Git status.
2. Understand: inspect existing behaviour and reproduce relevant failure.
3. Design: record evidence, constraints, alternatives, chosen approach, failure modes, and tests.
4. Plan: break into scoped steps.
5. Implement: focused changes with tests.
6. Verify: run checks, inspect diff, use independent review for high-impact changes where available.
7. Handoff: exact SHA, commands/results, failures, risks, next actions.
8. Integrate: PR and automated gates.

## Switching agent mid-task

Before stopping or hitting a usage/context limit:
- Stop starting new work.
- Save task status and decisions.
- Commit a coherent checkpoint to the task branch; mark incomplete work WIP.
- Record branch, exact HEAD SHA, and clean/dirty worktree status.
- Update task-specific `HANDOFF.md` with files inspected/changed, decisions, exact commands and actual results, failures, remaining work, and next action.
- Push the branch to GitHub where possible.
- If push is unavailable, preserve a patch and checksum.
- Next agent checks repository state independently and resumes from the handoff.

No task depends on seeing the previous chat.

## Parallel agents

One task per branch; one Git worktree per concurrently working agent. Never let two agents edit the same working directory. Assign path ownership. Shared schemas, public interfaces, licensing, architecture, migrations, and CI require an integration owner. Parallelize isolated research/modules and integrate sequentially.

## Original thinking

Agents must inspect before coding, challenge contradictions, compare alternatives for non-trivial decisions, explain the choice, identify edge cases, and define tests. An agent unable to inspect the repository or run tests may contribute research/review, but must not claim implementation is verified.

# 11. Quality and definition of done

A change is done only when acceptance criteria are met, tests are updated, relevant checks actually run, documentation is current, the diff is inspected, actual commands/results are recorded, and limitations are disclosed.

Test layers:
- Unit and regression tests.
- Property-based tests for invariants.
- Fuzzing for untrusted parsers and geometry inputs.
- Integration tests for database, ingestion, indexes, tiles, geocoding, routing, and publication.
- End-to-end data-to-product workflows.
- Golden geographic fixtures with documented source/rights.
- CRS, axis order, antimeridian, polar, topology, precision, identity, temporal, and licensing tests.
- Performance benchmarks.

A second AI opinion is supplementary, not proof. Do not weaken tests to make a task pass. Mark unrun tests `NOT RUN`.

Protect `main` with required CI checks. Human approval need not be routine in the autonomous workflow, but high-impact changes should receive independent automated adversarial review in addition to deterministic checks.

# 12. Repository layout

```text
meridian-geospatial-platform/
├── README.md
├── AGENTS.md
├── CLAUDE.md                         # thin adapter to AGENTS.md
├── PROJECT_STATUS.md
├── CONTRIBUTING.md
├── SECURITY.md
├── docs/
│   ├── MERIDIAN_MASTER_PROJECT_REPORT_v0.1.md
│   ├── architecture/
│   ├── agent-protocol/
│   ├── data/
│   ├── quality/
│   └── templates/
├── decisions/adr/
├── tasks/backlog/
├── tasks/active/
├── schemas/
├── source-manifests/
├── scripts/
├── tests/
└── .github/
    ├── ISSUE_TEMPLATE/
    ├── pull_request_template.md
    ├── copilot-instructions.md
    └── workflows/
```

Create implementation directories when real modules are selected; do not create dozens of empty services prematurely. Do not commit bulk geographic data to Git.

# 13. Technology candidates

Not frozen; benchmark before committing:
- PostgreSQL + PostGIS: operational store.
- Versioned object storage: immutable source archive.
- Parquet/GeoParquet: analytical/bulk data.
- COG: raster distribution.
- GeoPackage: portable/offline data.
- MVT and PMTiles: tile candidates.
- GEOS, PROJ, GDAL: geometry/CRS/format libraries where useful.
- Rust: core processing/services candidate.
- C++/Rust: renderer prototype candidates.
- TypeScript: web.
- Flutter/Dart: mobile candidate.
- Temporal: durable workflow orchestration candidate.

Use open-source dependencies where sensible while retaining control over the platform's own architecture, data model, APIs, and engine implementations. No stack choice is frozen until evidence or a prototype supports it.

# 14. Roadmap

- **M0 Architecture/research:** entity model, geometry model, source rights, boundaries, agent protocol, ADRs.
- **M1 Source intelligence:** registry, rights classification, acquisition, immutable archive, file profiling.
- **M2 Geographic foundation:** canonical entities, source IDs, geometry/history, provenance, relationships, reconciliation.
- **M3 Autonomous operations:** self-hosted agent runtime, durable workflows, validators, reproducible releases and rollback.
- **M4 Map infrastructure:** vector tile pipeline and original renderer prototype.
- **M5 Search/geocoding:** multilingual names, addresses, matching, ranking.
- **M6 Routing/navigation:** graph model, restrictions, pathfinding, map matching, offline routing.
- **M7 Public provider:** web/mobile clients, developer APIs, SDKs, downloads, hosted operations.
- **M8 Global expansion:** quality, freshness, advanced layers, scale, and performance.

# 15. First task

**GEO-0001 — Complete the Architecture Foundation.**

The first agent must produce an evidence-backed architecture baseline, not start coding. Deliver:
- Canonical entity/representation/source/observation/relationship model.
- Global geometry and CRS requirements.
- Source registry and licensing model.
- OSM isolation and interoperability design.
- Agent-independent task and handoff protocol.
- Storage/publication alternatives and trade-offs.
- Lifecycle semantics for the six initial feature classes.
- ADRs for decisions ready to freeze.
- Explicit open questions and validation experiments.

Acceptance requires consistency across project documents and a clear distinction between facts, proposals, assumptions, and unresolved questions.

# 16. Final rule

The goal is not to generate code quickly. The goal is to build correct, maintainable, independently verifiable geographic infrastructure—and preserve its quality even when the agent doing the work changes.
