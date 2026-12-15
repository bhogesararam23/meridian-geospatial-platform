# GEO-0008 — M6 Global Routing and Navigation Intelligence

**Status:** implemented

## Mission
Functional, self-hostable routing alpha: real road data → versioned
routing graph → real routes → navigation instructions → Meridian API →
Meridian renderer. No hosted routing APIs. No toy implementation.

## Base state (verified 2026-12-03)
- HEAD `bf32935` on `main`, clean tree. GEO-0007 (M5 search/geocoding)
  fully committed locally: 9 commits ahead of origin/main, all work
  present in working tree (search/, migration 0009, GEO-0007 task
  packet, RESULTS_M5.md). Next migration number: **0010**. Next ADR:
  check decisions/adr (ADR-0012 exists → use **ADR-0013**).
- Existing infra reused: workflow engine (leases/retries/idempotency),
  object storage, source registry/acquire/archive, FastAPI server
  pattern (meridian/search/server.py), renderer overlay pattern.

## Workstreams
A engine research+ADR · B road data/licensing · C network schema ·
D graph build pipeline · E routing engine+costing · F navigation ·
G advanced services (matrix/nearest/match/isochrone) · H API ·
I renderer · J offline packages · K ops integration · L correctness
tests · M benchmarks · N 3 adversarial reviews · O e2e demo ·
docs/handoff.

## Key constraints
- OSM = `osm` licence domain (evaluation-only, isolated). TIGER/Line =
  `open` domain (accepted_with_restrictions, CC0-equiv).
- Derived graph inherits union of input licence domains.
- Unknown attributes stay unknown; no fabricated speeds/restrictions.
