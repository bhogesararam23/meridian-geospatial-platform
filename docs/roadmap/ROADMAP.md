# Roadmap

The evidence-based sorting of what is verified, partial, or blocked is `docs/current/ROADMAP.md` (2026-12-13). This file remains the milestone sequence. Its M9 counts describe the earlier regional database, not the local pilot of 51,246 entities. The ADR-0016 pilot archive was later measured; see `benchmarks/results/tile_spool_candidate.json`.

This is a dependency-oriented sequence, not a delivery-date promise.

- **M0 — Architecture and research:** entity model, geometry model, source rights, subsystem contracts, agent protocol, ADRs.
- **M1 — Source intelligence:** source registry, rights classification, acquisition, immutable archive, file profiling.
- **M2 — Geographic foundation:** canonical entities, external IDs, geometry/history, provenance, relationships, reconciliation.
- **M3 — Autonomous operations:** self-hosted model/runtime evaluation, durable workflows, validators, reproducible releases, rollback.
- **M4 — Map infrastructure:** vector tile pipeline and original renderer prototype.
- **M5 — Search/geocoding:** multilingual names, addresses, matching, ranking.
- **M6 — Routing/navigation:** network graph, restrictions, pathfinding, map matching, offline routing.
- **M7 — Visual geographic engine:** raster/COG pipeline, raster + DEM tile serving, terrain/hillshade, multilingual typography, renderer raster sources.
- **M8 — Public provider & developer platform:** unified API gateway, API keys/scopes/rate limits, usage accounting, TypeScript + Python SDKs, web map, self-hosted deployment.
- **M9 — Global expansion:** quality, freshness, advanced layers, coverage, scale, performance. **Status (2026-12-06): in progress — partial checkpoints merged (PR #2, PR #3); NOT complete.** Delivered and measured: resumable global GeoNames staging (13.5 M features / 19.3 M alt names), 7 governed regional pilots (114,631 entities), regional search generations with federation, persistent measured coverage, snapshot-anchored freshness, load/backup benchmarks. Also delivered (partial): region registry + subset offline packages, per-unit dataset admission, route alternatives, NDVI pilot, Python SDK, gateway metrics, renderer label/visual regression. Open: pilot rebuild on the z3 tile bins (ADR-0016; mechanism landed 2026-12-06, real-release RSS not re-measured), further admissions, a second lawful road source, regional DEM/terrain, coverage explorer UI, TLS/PITR, independent review. Not complete; see `tasks/active/GEO-0011/TASK.md`.

Research and prototypes can overlap, but production engines must consume versioned data contracts.
