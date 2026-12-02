# GEO-0005 — M3: Autonomous Data Operations, Identity Resolution and Reproducible Releases

**Status:** completed (see HANDOFF.md; remote `main` verified)
**Branch:** `main` (direct-to-main policy)
**Start SHA:** `49e90bc` (verified = origin/main at task start)

## Scope

Operational layer on top of M2 canonical foundation:

- A. Baseline audit + dependency map
- B. Durable workflow engine (ADR-0007 decision: Temporal vs Postgres queue)
- C. Extraction adapters: GeoPackage, GeoParquet, Shapefile + versioned schema mapping
- D. Entity-resolution engine (signals, spatial blocking, persisted candidates, golden eval)
- E. H3 vs S2 blocking benchmark → ADR-0005 evidence
- F. Deterministic quality-assessment engine
- G. Publication manifests, export, release activation/rollback, reproducibility
- H. First real dataset pilot (or documented blocker)
- I. Observability + CLI
- E2E suite, benchmarks, 3 adversarial reviews, CI, docs

## Acceptance

See milestone directive §17 checklist. Key invariants:

- No agent writes canonical tables directly — proposals only.
- At-least-once activity delivery with idempotent effects (no exactly-once claims).
- No automatic merges from match scores alone.
- Releases immutable + content-addressed; rollback = new activation event.
- All tests use synthetic fixtures; real-source run evidenced or blocker recorded.
