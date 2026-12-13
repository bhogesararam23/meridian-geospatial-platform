# GEO-0014 — Campaign 04: productization & platform maturity

**Status:** in_progress  
**Priority:** critical  
**Integration owner:** repository owner  
**Assigned agent/role:** autonomous engineering agent  
**Branch:** `main` (default development branch per AGENTS.md §9.1)  
**Related ADRs:** ADR-0014, ADR-0015, ADR-0016; native promote TBD (#63)  
**Dependencies:** GEO-0010 (gateway/deploy), GEO-0011 (M9 partial), GEO-0012 (map product), GEO-0013 (data plane)

## Objective

Stop expanding disconnected experimental abstractions. Consolidate, integrate, deploy, measure, and productize Meridian so a person can use the map against a real stack with honest coverage and provenance.

## Background and observed current behaviour

- HEAD `74180af` matches `origin/main`. Canonical CI green on that SHA.
- Browser product exists (`renderer/`, GEO-0012) but journey verification is primarily `e2e/mock_journey.mjs`; `e2e/run.mjs` expects a live stack that CI does not start.
- Delaware TIGER routing is the only admitted road pilot with measured graph stats; directionality is `unknown` everywhere.
- Regional search packages (CH/JP/NZ etc.) exist without a matching lawful road product for those countries.
- Campaign 03 left many research/plan modules; #61 claims ~200 unreachable — **must recalculate** before disposal.
- Gateway #10 (connection pool off event loop) remains OPEN.

## Scope

### In scope

- Product capability matrix and MVP region definition (Phase 01).
- Real Compose integration + fixture + browser E2E against real gateway (Phase 02).
- Reachability inventory and disposition (#61) (Phase 03).
- Native promote/sunset policy (#63) (Phase 04).
- Independent eval scaffolding (#52) (Phase 05).
- Selected data/tile/admission fixes (#55–#57) (Phases 06–07).
- Packaging/deploy hardening (#17–#20, #23) (Phase 08).
- Gateway maturity leftovers (#10) and SDK contract tests (Phase 09).
- Ops drills evidence (Phase 10) and release verify CLI (Phase 11).
- Governance / verification ledger updates (Phase 12).

### Explicitly out of scope

- Root LICENSE; spool activation; OSM into open product; inventing directionality.
- Kafka/NATS/Redis/K8s/C++/WASM/WebGPU for novelty.
- Truncating or connecting agent automation to pilot DB `:55432`.

## Constraints and invariants

AGENTS.md; ENGINEERING_STATE.md “Do not repeat”; DATA_AND_LICENSING_POLICY; ADR-0008 OSM isolation.

## Acceptance criteria (campaign-level)

- [ ] Versioned product capability matrix with Available / Partial / Experimental / Unavailable / Not verified.
- [ ] MVP region chosen with written evidence and limitations.
- [ ] CI integration workflow builds image, starts compose, loads fixture, runs real-gateway browser journey, uploads failure artifacts.
- [ ] Reachability inventory regenerated at HEAD with disposition decisions (not a blind delete).
- [ ] ≥25 substantial work units logged in WORKLOG with commits and verification.
- [ ] ENGINEERING_STATE / VERIFICATION_LEDGER reflect actual CI and drills (NOT RUN marked).

## Design note

- **Evidence:** PRODUCT_ROADMAP P0 mock-only; RESULTS_M6/M9 Delaware TIGER; docs/current stale vs HEAD.
- **Alternatives for MVP region:** (a) Delaware full stack; (b) CH/JP/NZ search+tiles without routing; (c) synthetic tiny fixture-only “product”.
- **Chosen:** Delaware as **first usable regional product** for directions+search+tiles when published; tiny **synthetic fixture** for CI integration (not the 51k pilot). CH/JP/NZ remain Available for search/coverage demos, Unavailable for lawful directions.
- **Risks:** Over-claiming worldwide map; circular search metrics; activating unapproved tilesets.
- **Verification:** Real compose + Playwright; offline unit tests; throwaway `*_test` Postgres only.

## Implementation plan

See `EXECUTION_QUEUE.md`. Execute in priority order; discover further units from failures.

## Verification plan

- Unit/regression per work unit.
- Integration: compose fixture stack + `e2e/run.mjs` (or successor).
- Geographic/licensing: no new datasets without cards; OSM evaluation_only.
- Record exact commands/results in WORKLOG.

## Work log

See `WORKLOG.md`.

## Handoff

See `HANDOFF.md`.
